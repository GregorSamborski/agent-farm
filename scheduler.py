import time
import logging
from jobs import dispatch
from monitors import tick

if __name__ == "__main__":
    while True:
        try:
            dispatch()
            tick()
        except Exception:
            logging.exception("Dispatch failed")
            time.sleep(5)
        time.sleep(1)
