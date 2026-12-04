# eval-rubric

The scoring method behind `/eval-loop`: build a rubric for the task, score the output against it with calibrated anchors, and say exactly what would raise each score.

Start a loop with `/eval-loop "<task>" [--threshold 8] [--max-iterations 4] [--rubric "<focus>"]`. The work, the evaluation and the fixes alternate until the score clears the threshold or the iterations run out. How the loop runs is in [`hooks/eval-loop`](../../../hooks/eval-loop/).
