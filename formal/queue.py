"""Keep the lane interface unchanged and run the FIFO assertions separately."""
from pathlib import Path
src = Path("src/lane.v").read_text()
a,b = src.split("`ifdef FORMAL")
_,c = b.split("`endif")
Path("build/queue.v").write_text(a+Path("formal/queues.vh").read_text()+c)
