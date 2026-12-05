import json

from corgidrp_gui.core.queue import JobQueue
from corgidrp_gui.core.queue_items import QueueRequest
from corgidrp_gui.core.recipes import Recipe, RecipeStep


def _recipe(name, inputs=("a.fits",)):
    return Recipe(name=name, inputs=list(inputs), steps=[RecipeStep("prescan_biassub"), RecipeStep("save")])


def test_chain_scheduling_and_skip(tmp_path):
    q = JobQueue(str(tmp_path))
    events = []
    q.listeners.append(lambda e, j: events.append((e, j.name if j else None)))
    req = QueueRequest(chains=[[_recipe("one"), _recipe("two", ())], [_recipe("solo")]], outputdir=str(tmp_path / "out"))
    jobs = q.add_request(req)
    assert [j.name for j in jobs] == ["one", "two", "solo"]
    assert jobs[1].depends_on == jobs[0].id and jobs[0].chain_length == 2 and jobs[2].chain_length == 1
    assert all(j.recipe_path.endswith(".json") for j in jobs) and json.load(open(jobs[0].recipe_path))["name"] == "one"
    assert jobs[0].recipe.outputdir == str(tmp_path / "out")

    assert q.next_runnable() is jobs[0]           # 'two' waits for 'one'; 'solo' is after it in order
    q.prepare_launch(jobs[0])
    assert q.next_runnable() is None              # one worker
    q.max_workers = 2
    assert q.next_runnable() is jobs[2]           # 'two' still blocked by its dependency
    # 'one' finishes successfully with outputs -> 'two' gets them as inputs
    jobs[0].parser.feed_text("corgidrp_gui output: /x/a_l2a.fits\ncorgidrp_gui finished: status=ok elapsed=1")
    q.mark_finished(jobs[0], 0)
    assert jobs[0].status == "done" and jobs[0].outputs == ["/x/a_l2a.fits"]
    nxt = q.next_runnable()
    assert nxt is jobs[1]
    q.prepare_launch(nxt)
    assert nxt.inputs_from and open(nxt.inputs_from).read().strip() == "/x/a_l2a.fits"
    assert nxt.recipe.inputs == ["/x/a_l2a.fits"]
    # failure path: a failing head skips its dependents
    jobs[1].parser.feed_text("Walker step 1/2: prescan_biassub\nTraceback (most recent call last):\n  x\nValueError: boom\n")
    q.mark_finished(jobs[1], 1)
    assert jobs[1].status == "failed" and "prescan_biassub" in jobs[1].message and "boom" in jobs[1].message
    assert q.counts()["failed"] == 1
    assert ("finished", "two") in events and ("started", "one") in events


def test_skip_requeue_persist(tmp_path):
    q = JobQueue(str(tmp_path))
    jobs = q.add_request(QueueRequest(chains=[[_recipe("h"), _recipe("t", ())]], outputdir=str(tmp_path)))
    q.prepare_launch(jobs[0])
    q.mark_finished(jobs[0], 2)
    assert jobs[0].status == "failed" and jobs[1].status == "skipped"
    q.requeue(jobs[0])
    assert jobs[0].status == "waiting" and jobs[1].status == "waiting"
    assert q.jobs.index(jobs[0]) < q.jobs.index(jobs[1])
    q.paused = True
    assert q.next_runnable() is None
    q.paused = False
    q.prepare_launch(jobs[0])
    q.save()
    q2 = JobQueue(str(tmp_path))
    assert q2.load() == 2
    a, b = q2.jobs
    assert a.status == "aborted" and "closed" in a.message     # was running when saved
    assert b.status == "waiting" and b.depends_on == a.id and b.recipe.name == "t"
    q2.clear_finished()
    assert [j.name for j in q2.jobs] == ["t"]
    q2.remove(q2.jobs[0])
    assert not q2.jobs


def test_step_states_and_progress(tmp_path):
    q = JobQueue(str(tmp_path))
    (job,) = q.add_request(QueueRequest(chains=[[Recipe(name="r", inputs=["a"], steps=[RecipeStep("a1"), RecipeStep("b2", skip=True), RecipeStep("c3"), RecipeStep("save")])]], outputdir=str(tmp_path)))
    assert job.progress_text() == "—"
    q.prepare_launch(job)
    job.parser.feed_text("Walker step 1/4: a1\nWalker step 3/4: c3\n")
    states = job.step_states()
    assert [s[1] for s in states] == ["done", "skipped", "running", "pending"]
    assert job.progress_text() == "3/4"
    job.parser.feed_text("corgidrp_gui finished: status=ok elapsed=2")
    q.mark_finished(job, 0)
    assert [s[1] for s in job.step_states()] == ["done", "skipped", "done", "pending"]
    assert job.progress_text() == "4/4"


def test_job_log_file_survives_removal_and_reload(tmp_path):
    q = JobQueue(str(tmp_path))
    job = q.add_request(QueueRequest(chains=[[_recipe("lg")]], outputdir=str(tmp_path)))[0]
    assert job.log_path == job.recipe_path[:-len(".json")] + ".log"
    q.prepare_launch(job)
    for line in ("Walker step 1/2: prescan_biassub", "Traceback (most recent call last):", "  x",
                 "ValueError: inhomogeneous shape"):
        job.parser.feed(line, "stdout")
        job.append_log(line)
    q.mark_finished(job, 1)
    text = open(job.log_path).read()
    assert "# recipe: " + job.recipe_path in text and "ValueError: inhomogeneous shape" in text
    assert "# failed (exit code 1): step 1/2 prescan_biassub" in text
    assert job._log_file is None
    q.save()
    q.remove(job)
    assert open(job.log_path).read() == text          # the file outlives the queue entry
    q2 = JobQueue(str(tmp_path))
    q2.load()
    old = q2.get(job.id)
    assert old.log == [] and "ValueError: inhomogeneous shape" in old.saved_log()
    # a re-run starts a fresh file
    q2.requeue(old)
    q2.prepare_launch(old)
    q2.mark_finished(old, 0)
    assert "inhomogeneous" not in open(old.log_path).read()


def test_chunked_job_progress_and_failure(tmp_path):
    q = JobQueue(str(tmp_path))
    job = q.add_request(QueueRequest(chains=[[_recipe("ch", [f"f{i}.fits" for i in range(450)])]],
                                     outputdir=str(tmp_path)))[0]
    q.prepare_launch(job)
    head = "corgidrp_gui recipe: name=ch steps=2 inputs=450 outputdir=/out\n"
    chunk = ("Executing recipe: ch\nnumber of frames:  200\nProcessing frames in chunks of 200 frames\n"
             "Walker step 1/2: prescan_biassub\nWalker step 2/2: save\n")
    job.parser.feed_text(head + chunk + "Executing recipe: ch\nnumber of frames:  200\n"
                         "Processing frames in chunks of 200 frames\nWalker step 1/2: prescan_biassub\n")
    assert job.progress_text() == "1/2 · chunk 2/3"
    # chunk 2: step 1 running, step 2 pending again (it ran in chunk 1 only)
    assert [st for _n, st, _e in job.step_states()] == ["running", "pending"]
    job.parser.feed_text("Traceback (most recent call last):\n  x\nMemoryError: out of memory\n")
    q.mark_finished(job, 1)
    assert job.status == "failed" and job.message.startswith("step 1/2 prescan_biassub (chunk 2/3): MemoryError")
    assert job.progress_text() == "1/2 · chunk 2/3"


def test_split_parts_share_outputs(tmp_path):
    q = JobQueue(str(tmp_path))
    out = str(tmp_path / "out")
    # two parts split from one input list (each a 2-recipe chain), plus an unrelated recipe
    jobs = q.add_request(QueueRequest(
        chains=[[_recipe("p1a"), _recipe("p1b")], [_recipe("p2a"), _recipe("p2b")], [_recipe("other")]],
        outputdir=out, input_sets=["g", "g", "h"]))
    p1a, p1b, p2a, p2b, other = jobs
    for j, files in ((p1a, ["a1.fits"]), (p1b, ["b1.fits", "/abs/b1x.fits"]), (p2a, ["a2.fits"]),
                     (p2b, ["b2.fits"]), (other, ["o.fits"])):
        j.status, j.outputs = "done", files
    paths, sibs = q.set_outputs(p1b)
    assert sibs == [p1b, p2b]                                 # last recipe of each chain: the final products
    assert paths == [f"{out}/b1.fits", "/abs/b1x.fits", f"{out}/b2.fits"]
    assert q.split_siblings(p2a) == [p1a, p2a]                # earlier in the chain: the same position
    assert q.split_siblings(other) == [other]
    # without input_sets every chain stands alone
    solo = q.add_request(QueueRequest(chains=[[_recipe("x")], [_recipe("y")]], outputdir=out))
    assert q.split_siblings(solo[0]) == [solo[0]]
    # the grouping survives a restart
    q.save()
    q2 = JobQueue(str(tmp_path))
    q2.load()
    assert [j.name for j in q2.split_siblings(q2.get(p1b.id))] == ["p1b", "p2b"]
