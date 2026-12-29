
import os
import logging
from functools import wraps
from app.config import settings
from dotenv import load_dotenv
load_dotenv()
log=logging.getLogger(__name__)
def initialize():
    if not settings().RIUS_API_KEY or settings().RIUS_DISABLED in ('1','true','yes'):
        log.error('Rius API key not set')
        return
    try:
        import rius
        rius.init(service_name=os.getenv('RIUS_SERVICE_NAME','RAG project 1965'))
        log.info('Rius initialized')
    except Exception as e:
        log.exception("Rius initialization failed; application will continue without telemetry")

def trace(name):
    def wrapper(func):
        try:
            import rius
            return rius.observe(name=name,capture_input=False, capture_output=False)(func)
        except ImportError:
            return func
    return wrapper




