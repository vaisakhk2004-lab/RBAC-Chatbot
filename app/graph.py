from langgraph.graph import START,END,StateGraph
from app.config import settings
from app.observability import trace
from app.aws import answer, embed_query
from app.vector import search,search_id
from typing import TypedDict,Any
from typing import Annotated
from operator import add
from app.guardrails.rails import guard_input,guard_output
from app.re_ranking import re_rank
import re
class State(TypedDict,total=False):
    question: str
    principal: Any
    passages: list
    answer: str
    sources: list
    status: str
    history: Annotated[list,add]
@trace('after_guard')
def after_guard(state:State):
    return "retrieve" if state.get('status')=='ok' else 'end'
@trace("retrieve")
def retrieve(state:State):
    p=state['principal']
    prior_question=[m['content'] for m in state.get('history',[]) if m['role']=='user']
    query=(prior_question[-1] + '\nfollow-up:' +state['question']) if prior_question else state['question']
    vector=embed_query(query)
    found_id=re.search(r"\b[A-Z]+\d{3,}\b", state['question'].upper())
    if  found_id:
        emp_id = found_id.group()
        hits=search_id(emp_id=emp_id, user=p.tenant, groups=p.groups).matches
        passages = [m for m in hits if m.score > settings().MIN_SCORE]
        sources = [{'index': i + 1, 'title': m.title, 'text': m.chunk_text[:320]}
                   for i, m in enumerate(passages)]
    else:
        hits = search(vector=vector, user=p.tenant, groups=p.groups).matches
        candidates = [m for m in hits if m.score > settings().MIN_SCORE]
        passages = re_rank(query, candidates, top_n=3)
        sources = [{'index': i + 1, 'title': m.title, 'text': m.chunk_text[:320]}
                   for i, m in enumerate(passages)]
    return {'passages':passages,'sources':sources}
def route(s:State):
    return 'generate' if s.get('passages') else 'no_evidence'

@trace("no_evidence")
def no_evidence(state:State):
    return {'answer':'I could not find supporting evidence in documents you are authorized to access.','status':'no_evidence'}
@trace('generate')
def generate(state:State):
    try:
        evidence='\n\n'.join(f"([{i + 1}]{passage.title}:{passage.chunk_text}" for i,passage in enumerate(state['passages']))
        response=answer(question=state['question'],evidence=evidence,history=state.get('history', []))
        return {'answer': response, 'status': 'answered',
            'history': [{'role': 'user', 'content': state['question']},
                        {'role': 'assistant', 'content': response}]}
    except Exception :
        return {'answer': "Sorry we are facing some internal problems.Please try after sometime" , 'status': 'failed'}
@trace('after_generate')
def after_generate(state: State):
    return 'guard_output' if state.get('status') == 'answered' else 'end'
def make_graph():
    g=StateGraph(State)
    for name,fn in [('guard_input',guard_input),('retrieve',retrieve),('no_evidence',no_evidence),('generate',generate),('guard_output',guard_output)]:
        g.add_node(name,fn)
    g.add_edge(START,'guard_input')
    g.add_conditional_edges('guard_input',after_guard,{'retrieve':'retrieve','end':END})
    g.add_conditional_edges('retrieve', route, {'generate': 'generate', 'no_evidence': 'no_evidence'})
    g.add_conditional_edges('generate', after_generate, {'guard_output': 'guard_output', 'end': END})
    g.add_edge('guard_output', END)
    g.add_edge('no_evidence', END)
    return g.compile()


