"""Ground-truth labeling: Triple-Barrier benchmark plus execution replay.

The fixed-barrier labeler (data/qi_data.py) is a research benchmark. For
strategies with dynamic exits (trailing stops), execution_replay.py
re-runs the actual JS exit mechanics so labels match what the simulator
would really have done.
"""
