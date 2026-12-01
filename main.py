import os
os.environ.setdefault("MKL_THREADING_LAYER", "SEQUENTIAL")
os.environ.setdefault("MKL_NUM_THREADS", "1")

from fiberstudio.app import main

if __name__ == "__main__":
    raise SystemExit(main())
