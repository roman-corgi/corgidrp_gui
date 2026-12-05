from corgidrp_gui.core.progress import ProgressParser

OK_RUN = """corgidrp_gui recipe: name=l1_to_l2a_basic steps=6 inputs=14 outputdir=/out
Executing recipe: l1_to_l2a_basic
number of frames:  14
Walker step 1/6: prescan_biassub
Walker step 2/6: discard_setup_frames
some random print from a step
/x/y.py:12: UserWarning: something odd
Walker step 3/6: detect_cosmic_rays
corgidrp_gui output: /out/a_l2a.fits
corgidrp_gui output: /out/b_l2a.fits
corgidrp_gui finished: status=ok elapsed=12.3 outputs=2
"""

FAILED_RUN = """Executing recipe: l2a_to_l2b
number of frames:  1
Walker step 1/15: frame_select
Walker step 2/15: convert_to_electrons
Traceback (most recent call last):
  File "walker.py", line 541, in _fill_in_calib_files
    best_cal_file = this_caldb.get_calib(ref_frame, calib_dtype)
ValueError: No valid FlatField calibration in caldb located at /x.csv
corgidrp_gui finished: status=error elapsed=3.0 error=ValueError
"""


def test_ok_run():
    t = [0.0]
    p = ProgressParser(clock=lambda: t.__setitem__(0, t[0] + 1.0) or t[0])
    kinds = [e.kind for e in p.feed_text(OK_RUN)]
    assert kinds.count("step") == 3 and "warning" in kinds and kinds.count("output") == 2
    assert p.recipe_name == "l1_to_l2a_basic" and p.n_frames == 14 and p.total_steps == 6
    assert [s.name for s in p.steps] == ["prescan_biassub", "discard_setup_frames", "detect_cosmic_rays"]
    assert p.steps[0].elapsed == 1.0 and p.steps[1].ended is not None
    assert p.outputs == ["/out/a_l2a.fits", "/out/b_l2a.fits"]
    assert p.finished is True and not p.errors
    assert p.fraction_done == 0.5


def test_failed_run():
    p = ProgressParser()
    events = p.feed_text(FAILED_RUN)
    err = [e for e in events if e.kind == "error"]
    assert len(err) == 1 and err[0].data["type"] == "ValueError" and err[0].data["step"] == "convert_to_electrons"
    assert p.finished is False
    assert p.failing_step().name == "convert_to_electrons"
    assert "Traceback" in p.traceback_text() and "ValueError" in p.traceback_text()


def _chunk(k, n_frames, chunk_line=True):
    return (f"Executing recipe: l1_to_l2a_basic\nnumber of frames:  {n_frames}\n"
            + ("Processing frames in chunks of 200 frames\n" if chunk_line else "")
            + "Walker step 1/2: prescan_biassub\nWalker step 2/2: save\n")


CHUNKED_HEAD = "corgidrp_gui recipe: name=l1_to_l2a_basic steps=2 inputs=450 outputdir=/out\n"


def test_chunked_run_counts_every_chunk():
    p = ProgressParser()
    p.feed_text(CHUNKED_HEAD + _chunk(1, 200))
    assert p.n_chunks == 3 and p.chunked and p.chunk == 1 and p.total_step_runs == 6
    assert p.fraction_done == 1 / 6                       # step 2 of chunk 1 still running
    p.feed_text(_chunk(2, 200)[:-len("Walker step 2/2: save\n")])
    assert p.chunk == 2 and p.current_step.chunk == 2 and p.fraction_done == 2 / 6
    assert p.position_text() == "Chunk 2 of 3 · Step 1 of 2: prescan_biassub"
    assert [s.index for s in p.chunk_steps()] == [1] and len(p.chunk_steps(1)) == 2
    p.feed_text("Walker step 2/2: save\n" + _chunk(3, 50) + "corgidrp_gui finished: status=ok elapsed=9 outputs=450\n")
    assert p.fraction_done == 1.0 and p.frames_read == 450 and p.n_chunks == 3
    assert set(p.step_elapsed()) == {1, 2}


def test_unchunked_run_is_one_chunk():
    p = ProgressParser()
    p.feed_text(OK_RUN)
    assert p.n_chunks == 1 and not p.chunked and p.position_text() == "Step 3 of 6: detect_cosmic_rays"
