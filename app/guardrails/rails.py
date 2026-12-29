
import logging
import os
from app.aws import client
from app.config import settings
os.environ["NEMOGUARDRAILS_LLM_FRAMEWORK"] = "langchain"
from nemoguardrails import RailsConfig, LLMRails
from app.observability import trace
CONFIG_DIR =r"C:\Users\VYSHAK\Downloads\Multi-Model-RAG\app\guardrails"
config=RailsConfig.from_path(CONFIG_DIR)
rails=LLMRails(config=config)
log = logging.getLogger(__name__)


@trace('run_rails')
async def run_rails(messages:list,source: str='input' ):
      res=await rails.generate_async(messages=messages,options={'rails':[source],'log': {"activated_rails": True}})
      stopped = any(r.stop for r in (res.log.activated_rails or []))
      if stopped:
          return {'status':'guardrails fired','answer':res.response[0]["content"]}
      return {'status': 'ok'}
@trace('guard_input')
async def guard_input(state: dict):
    try:
        text= await run_rails(
            [{'role': 'user', 'content': state['question']}], 'input')
    except Exception:
        log.exception('input guard failed')
        return {'status': 'failed',
                'answer': 'Sorry, something went wrong on our side. Please try again.'}
    if text['status']=='guardrails fired':
        return {'status': 'blocked', 'answer': text['answer']}
    return {'status': 'ok'}

@trace('guard_output')
async def guard_output(state: dict):
    try:
        res= await run_rails(
            [{'role': 'user', 'content': state['question']},
             {'role': 'assistant', 'content': state['answer']}], 'output')
    except Exception:
        log.exception('output guard failed')
        return {'status': 'failed',
                'answer': 'Sorry, something went wrong on our side. Please try again.'}
    if res['status'] == 'guardrails fired':
        return {'status': 'blocked', 'answer': res['answer']}
    return {'status': 'ok'}




