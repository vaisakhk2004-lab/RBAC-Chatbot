import logging
import time
logging.basicConfig(level=logging.DEBUG)

from app.observability import initialize, trace
initialize()

@trace("manual_test")
def hello():
    return "ok"

hello()
time.sleep(15)      # give it time to send