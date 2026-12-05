"""The recipe queue: jobs, chain dependencies, persistence. No Qt, no processes.

The Status Console owns a :class:`JobQueue`, asks it for the next runnable job,
starts a runner process for it, and reports the result back with
:meth:`JobQueue.mark_finished`. Chained recipes (recipe k+1 runs on the outputs
of recipe k) are jobs that depend on each other; a failure skips the rest of its
chain.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import IO

from .progress import ProgressParser
from .queue_items import QueueRequest
from .recipes import Recipe

__all__ = ["RecipeJob", "JobQueue", "STATUSES", "queue_dir"]

STATUSES = ("waiting", "running", "done", "failed", "aborted", "skipped")


def queue_dir() -> str:
    d = os.environ.get("CORGIDRP_GUI_HOME") or os.path.join(os.path.expanduser("~"), ".corgidrp_gui")
    d = os.path.join(d, "queue")
    os.makedirs(d, exist_ok=True)
    return d


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name) or "recipe"


@dataclass
class RecipeJob:
    id: str
    recipe: Recipe
    recipe_path: str                       # JSON written at enqueue time; what the runner reads
    outputdir: str
    chain_id: str
    chain_index: int
    chain_length: int
    depends_on: str | None = None          # job id whose outputs become our inputs
    input_set: str = ""                    # shared by the split parts of one input list (empty: its chain alone)
    source: str = "parser"
    status: str = "waiting"
    created: float = field(default_factory=time.time)
    started: float | None = None
    ended: float | None = None
    returncode: int | None = None
    pid: int | None = None
    outputs: list[str] = field(default_factory=list)
    inputs_from: str | None = None         # list file handed to the runner for chained jobs
    message: str = ""
    parser: ProgressParser = field(default_factory=ProgressParser, repr=False)
    log: list[str] = field(default_factory=list, repr=False)
    max_log_lines: int = 5000
    _log_file: IO[str] | None = field(default=None, repr=False, compare=False)

    # -- derived ------------------------------------------------------------
    @property
    def name(self) -> str:
        return self.recipe.name

    @property
    def n_inputs(self) -> int:
        return len(self.recipe.inputs)

    @property
    def set_id(self) -> str:
        """What groups this job with the other split parts of its input list."""
        return self.input_set or self.chain_id

    @property
    def is_last_in_chain(self) -> bool:
        return self.chain_index >= self.chain_length - 1

    @property
    def is_chained(self) -> bool:
        return self.chain_length > 1

    @property
    def chain_label(self) -> str:
        return f"{self.chain_index + 1}/{self.chain_length}" if self.is_chained else ""

    @property
    def elapsed(self) -> float | None:
        if self.started is None:
            return None
        return (self.ended or time.time()) - self.started

    @property
    def active(self) -> bool:
        return self.status in ("waiting", "running")

    def progress_text(self) -> str:
        """Step i/n of the current pass, with the chunk c/k when the recipe processes in chunks."""
        p = self.parser
        total = p.total_steps or len(self.recipe.steps)
        if self.status == "waiting":
            return "—"
        k = p.n_chunks
        chunk = f" · chunk {{}}/{k}" if k > 1 else ""
        if self.status == "done":
            return f"{total}/{total}" + chunk.format(k)
        if self.status == "running":
            cur = p.current_step
            return (f"{cur.index}/{cur.total}" if cur else f"0/{total}") + chunk.format(cur.chunk if cur else max(p.chunk, 1))
        done = len([s for s in p.chunk_steps() if s.ended is not None])
        return f"{done}/{total}" + chunk.format(max(p.chunk, 1))

    @property
    def log_path(self) -> str:
        """The run's full log, next to its recipe JSON in the queue folder; kept after the job leaves the queue."""
        return os.path.splitext(self.recipe_path)[0] + ".log"

    def append_log(self, line: str):
        self.log.append(line)
        if len(self.log) > self.max_log_lines:
            del self.log[: len(self.log) - self.max_log_lines]
        if self._log_file is not None:
            try:
                self._log_file.write(line + "\n")
                self._log_file.flush()
            except OSError:
                self.close_log_file()

    def open_log_file(self, header: list[str] = ()):
        """Start a fresh log file for this run (a re-run overwrites the last one)."""
        self.close_log_file()
        try:
            self._log_file = open(self.log_path, "w", encoding="utf-8")
        except OSError:
            self._log_file = None
            return
        for line in header:
            self.append_log(line)

    def close_log_file(self, footer: list[str] = ()):
        if self._log_file is None:
            return
        for line in footer:
            self.append_log(line)
        try:
            self._log_file.close()
        except OSError:
            pass
        self._log_file = None

    def saved_log(self) -> list[str]:
        """The last ``max_log_lines`` lines of the log file ([] when there is none)."""
        try:
            with open(self.log_path, encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
        except OSError:
            return []
        return lines[-self.max_log_lines:]

    def step_states(self) -> list[tuple[str, str, float | None]]:
        """(step name, done|running|pending|skipped, elapsed) per recipe step, for the step strip."""
        names = self.recipe.step_names
        # only the current chunk decides done/running/pending (every chunk runs every step again);
        # the time shown is summed over all chunks so far
        timings = {s.index - 1: s for s in self.parser.chunk_steps()}
        totals = self.parser.step_elapsed()
        out = []
        cur = self.parser.current_step.index - 1 if self.parser.current_step else None
        for i, n in enumerate(names):
            st = self.recipe.steps[i]
            if st.skip:
                out.append((n, "skipped", None))
                continue
            t = timings.get(i)
            if t is None and self.status == "done" and totals.get(i + 1) is not None:
                out.append((n, "done", totals[i + 1]))
            elif t is not None and (t.ended is not None or self.status in ("done",)):
                out.append((n, "done", totals.get(i + 1, t.elapsed)))
            elif t is not None and self.status == "running" and i == cur:
                out.append((n, "running", totals.get(i + 1, t.elapsed)))
            elif t is not None and self.status in ("failed", "aborted"):
                out.append((n, "failed", totals.get(i + 1, t.elapsed)))
            else:
                out.append((n, "pending", None))
        return out

    def resolved_calibs(self) -> list[tuple[str, str, str]]:
        """(step, label, file) for calibrations the recipe names explicitly."""
        out = []
        for s in self.recipe.steps:
            for label, spec in (s.calibs or {}).items():
                if isinstance(spec, str) and "AUTOMATIC" not in spec.upper():
                    out.append((s.name, label, spec))
                elif spec is None:
                    out.append((s.name, label, "(none)"))
        return out

    def to_record(self) -> dict:
        return {
            "id": self.id, "name": self.name, "recipe_path": self.recipe_path, "outputdir": self.outputdir,
            "chain_id": self.chain_id, "chain_index": self.chain_index, "chain_length": self.chain_length,
            "depends_on": self.depends_on, "input_set": self.input_set, "source": self.source, "status": self.status,
            "created": self.created, "started": self.started, "ended": self.ended,
            "returncode": self.returncode, "outputs": self.outputs, "inputs_from": self.inputs_from,
            "message": self.message, "n_inputs": self.n_inputs, "n_steps": len(self.recipe.steps),
            "log_path": self.log_path,
        }


class JobQueue:
    """Ordered jobs plus the rules for which may run next."""

    def __init__(self, store_dir: str | None = None):
        self.store_dir = store_dir or queue_dir()
        self.jobs: list[RecipeJob] = []
        self.paused = False
        self.max_workers = 1
        self.listeners: list = []          # callables(event: str, job: RecipeJob | None)

    # -- events --------------------------------------------------------------
    def _emit(self, event: str, job: RecipeJob | None = None):
        for cb in list(self.listeners):
            cb(event, job)

    # -- enqueue -------------------------------------------------------------
    def add_request(self, req: QueueRequest) -> list[RecipeJob]:
        """Write each recipe to the queue folder and create its job(s)."""
        added = []
        stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        labels = req.input_sets if req.input_sets and len(req.input_sets) == len(req.chains) else None
        set_ids: dict[str, str] = {}
        for c, chain in enumerate(req.chains):
            chain_id = uuid.uuid4().hex[:8]
            input_set = set_ids.setdefault(str(labels[c]), uuid.uuid4().hex[:8]) if labels else ""
            prev: RecipeJob | None = None
            for k, recipe in enumerate(chain):
                r = recipe.copy()
                if not r.outputdir:
                    r.outputdir = req.outputdir
                job_id = f"{stamp}_{uuid.uuid4().hex[:6]}"
                path = os.path.join(self.store_dir, f"{job_id}_{_safe(r.name)}.json")
                r.save(path)
                job = RecipeJob(id=job_id, recipe=r, recipe_path=path, outputdir=r.outputdir or req.outputdir,
                                chain_id=chain_id, chain_index=k, chain_length=len(chain),
                                depends_on=prev.id if prev else None, input_set=input_set, source=req.source)
                if req.cpgs_xml:
                    job.message = f"CPGS XML: {req.cpgs_xml}"
                self.jobs.append(job)
                added.append(job)
                prev = job
        for j in added:
            self._emit("added", j)
        return added

    # -- scheduling ------------------------------------------------------------
    def get(self, job_id: str) -> RecipeJob | None:
        return next((j for j in self.jobs if j.id == job_id), None)

    @property
    def running(self) -> list[RecipeJob]:
        return [j for j in self.jobs if j.status == "running"]

    @property
    def waiting(self) -> list[RecipeJob]:
        return [j for j in self.jobs if j.status == "waiting"]

    def counts(self) -> dict[str, int]:
        c = {s: 0 for s in STATUSES}
        for j in self.jobs:
            c[j.status] += 1
        return c

    def next_runnable(self) -> RecipeJob | None:
        if self.paused or len(self.running) >= self.max_workers:
            return None
        for j in self.jobs:
            if j.status != "waiting":
                continue
            if j.depends_on is None:
                return j
            dep = self.get(j.depends_on)
            if dep is None or dep.status == "done":
                return j
        return None

    def prepare_launch(self, job: RecipeJob) -> RecipeJob:
        """Resolve chained inputs (writes the --inputs-from list) and mark running."""
        if job.depends_on:
            dep = self.get(job.depends_on)
            if dep is not None and dep.outputs:
                lst = os.path.join(self.store_dir, f"{job.id}_inputs.txt")
                with open(lst, "w") as f:
                    f.write("\n".join(dep.outputs) + "\n")
                job.inputs_from = lst
                job.recipe.inputs = list(dep.outputs)
        job.status = "running"
        job.started = time.time()
        job.ended = None
        job.parser = ProgressParser()
        job.log = []
        job.open_log_file([f"# {job.name}  job {job.id}",
                           f"# started {_dt.datetime.fromtimestamp(job.started).isoformat(timespec='seconds')}",
                           f"# recipe: {job.recipe_path}",
                           f"# outputdir: {job.outputdir}",
                           f"# inputs: {job.n_inputs}" + (f" (from {job.inputs_from})" if job.inputs_from else ""),
                           ""])
        self._emit("started", job)
        return job

    def mark_finished(self, job: RecipeJob, returncode: int | None, aborted: bool = False):
        job.ended = time.time()
        job.returncode = returncode
        p = job.parser
        if aborted:
            job.status = "aborted"
            job.message = "aborted by user"
        elif returncode == 0 and p.finished is not False:
            job.status = "done"
            job.outputs = list(p.outputs)
            job.message = f"{len(job.outputs)} output file{'s' if len(job.outputs) != 1 else ''}"
        else:
            job.status = "failed"
            fail = p.failing_step()
            err = p.errors[-1] if p.errors else f"exit code {returncode}"
            where = ""
            if fail:
                where = f"step {fail.index}/{fail.total} {fail.name}"
                if p.chunked:
                    where += f" (chunk {fail.chunk}/{p.n_chunks})"
                where += ": "
            job.message = where + err
        footer = ["", f"# {job.status} (exit code {returncode}): {job.message}",
                  f"# ended {_dt.datetime.fromtimestamp(job.ended).isoformat(timespec='seconds')}"]
        tb = p.traceback_text()
        if tb and tb not in "\n".join(job.log):
            footer[1:1] = [tb]
        job.close_log_file(footer)
        if job.status != "done":
            self._skip_dependents(job)
        self._emit("finished", job)

    def _skip_dependents(self, job: RecipeJob):
        for j in self.jobs:
            if j.status == "waiting" and j.depends_on == job.id:
                j.status = "skipped"
                j.message = f"skipped: {job.name} did not finish"
                self._emit("finished", j)
                self._skip_dependents(j)

    def split_siblings(self, job: RecipeJob) -> list[RecipeJob]:
        """``job`` and the jobs at the same place in the other split parts of its input list, in queue order.

        For the last recipe of a chain that is the last recipe of every chain of the set (the final products);
        for an earlier one, the recipes at the same position in each chain.
        """
        sid = job.set_id
        out = []
        for j in self.jobs:
            if j.set_id != sid:
                continue
            same = j.is_last_in_chain if job.is_last_in_chain else j.chain_index == job.chain_index
            if same:
                out.append(j)
        return out

    def set_outputs(self, job: RecipeJob) -> tuple[list[str], list[RecipeJob]]:
        """Output paths of ``job`` and its split siblings (absolute, in queue order, no duplicates),
        and the siblings themselves."""
        sibs = self.split_siblings(job)
        seen, paths = set(), []
        for j in sibs:
            for p in j.outputs:
                p = p if os.path.isabs(p) else os.path.join(j.outputdir, p)
                if p not in seen:
                    seen.add(p)
                    paths.append(p)
        return paths, sibs

    # -- user actions ----------------------------------------------------------
    def requeue(self, job: RecipeJob) -> RecipeJob:
        """Put a finished job back at the end of the queue (same recipe file)."""
        if job.status == "running":
            return job
        job.status = "waiting"
        job.started = job.ended = None
        job.returncode = None
        job.outputs = []
        job.message = ""
        job.parser = ProgressParser()
        job.close_log_file()
        job.log = []
        self.jobs.remove(job)
        self.jobs.append(job)
        # a re-queued chain head re-enables its skipped dependents
        for j in self.jobs:
            if j.depends_on == job.id and j.status == "skipped":
                self.requeue(j)
        self._emit("added", job)
        return job

    def remove(self, job: RecipeJob):
        if job.status == "running":
            return
        self.jobs.remove(job)
        self._emit("removed", job)

    def clear_finished(self):
        for j in [j for j in self.jobs if j.status in ("done", "failed", "aborted", "skipped")]:
            self.jobs.remove(j)
        self._emit("cleared", None)

    def move(self, job: RecipeJob, delta: int):
        i = self.jobs.index(job)
        k = max(0, min(len(self.jobs) - 1, i + delta))
        if k != i and job.status == "waiting":
            self.jobs.insert(k, self.jobs.pop(i))
            self._emit("reordered", job)

    # -- persistence -----------------------------------------------------------
    def state_path(self) -> str:
        return os.path.join(self.store_dir, "queue_state.json")

    def save(self):
        data = {"saved": _dt.datetime.now().isoformat(timespec="seconds"), "max_workers": self.max_workers,
                "jobs": [j.to_record() for j in self.jobs][-300:]}
        tmp = self.state_path() + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, self.state_path())

    def load(self) -> int:
        """Restore waiting jobs (and recent history) from disk. Running jobs become 'aborted'."""
        p = self.state_path()
        if not os.path.exists(p):
            return 0
        try:
            with open(p) as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return 0
        self.max_workers = int(data.get("max_workers", 1))
        n = 0
        for rec in data.get("jobs", []):
            if not os.path.exists(rec.get("recipe_path", "")):
                continue
            try:
                recipe = Recipe.load(rec["recipe_path"])
            except (OSError, ValueError):
                continue
            job = RecipeJob(id=rec["id"], recipe=recipe, recipe_path=rec["recipe_path"], outputdir=rec.get("outputdir", ""),
                            chain_id=rec.get("chain_id", ""), chain_index=rec.get("chain_index", 0),
                            chain_length=rec.get("chain_length", 1), depends_on=rec.get("depends_on"),
                            input_set=rec.get("input_set", ""),
                            source=rec.get("source", "parser"), status=rec.get("status", "waiting"),
                            created=rec.get("created", time.time()), started=rec.get("started"), ended=rec.get("ended"),
                            returncode=rec.get("returncode"), outputs=list(rec.get("outputs", [])),
                            inputs_from=rec.get("inputs_from"), message=rec.get("message", ""))
            if job.status == "running":
                job.status = "aborted"
                job.message = "GUI closed while running"
                job.ended = job.ended or time.time()
            self.jobs.append(job)
            n += 1
        self._emit("cleared", None)
        return n
