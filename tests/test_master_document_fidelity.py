"""Reviewed tab scoping and supported text styles against the actual API adapter."""
import copy
import json
from types import SimpleNamespace

import httpx
import pytest
from core.google.accounts import GoogleService
from core.google.operations import GoogleOperations
from core.google.services import GoogleServices, GoogleServiceError
from core.store import Store
from desktop.personal_tasks import parse_management as parse


@pytest.fixture
def document_api(tmp_path):
    text='😀 தமிழ் Heading\n'
    length=len(text.encode('utf-16-le'))//2
    state={'revisionId':'r1','title':'Fixture','tabs':[
        {'tabProperties':{'tabId':tab,'title':tab},'documentTab':{'body':{'content':[
            {'paragraph':{'elements':[{'startIndex':1,'endIndex':1+length,
                'textRun':{'content':text,'textStyle':{}}}]}}]}}} for tab in ('first','child')]}
    accounts=SimpleNamespace(require=lambda service,write=False:'synthetic-fixture',
        account=lambda:SimpleNamespace(services={GoogleService.DOCS.value:{'consent_id':'fixture','write':True}}))
    posts=[]
    mode={'drop_style':False,'change_other_tab':False}
    def reply(request):
        if request.method=='GET':return httpx.Response(200,json=state)
        body=json.loads(request.content);posts.append(body)
        assert body['writeControl']=={'requiredRevisionId':'r1'}
        change=body['requests'][0]
        if 'updateTextStyle' in change:
            change=change['updateTextStyle']
            target=next(t for t in state['tabs'] if t['tabProperties']['tabId']==change['range']['tabId'])
            if not mode['drop_style']:
                target['documentTab']['body']['content'][0]['paragraph']['elements'][0]['textRun']['textStyle'].update(change['textStyle'])
            if mode['change_other_tab']:
                state['tabs'][0]['tabProperties']['title']='unreviewed edit'
        else:
            change=change['replaceAllText']
            for tab in state['tabs']:
                if tab['tabProperties']['tabId'] in change['tabsCriteria']['tabIds']:
                    run=tab['documentTab']['body']['content'][0]['paragraph']['elements'][0]['textRun']
                    run['content']=run['content'].replace(change['containsText']['text'],change['replaceText'])
        state['revisionId']='r2'
        return httpx.Response(200,json={})
    services=GoogleServices(accounts,transport=reply)
    store=Store(tmp_path/'history.sqlite3')
    return GoogleOperations(services,store),state,posts,mode


def test_style_is_reviewed_utf16_scoped_single_use_and_read_back(document_api):
    operations,state,posts,mode=document_api
    plan=operations.prepare('format_document',{'id':'doc','tab_id':'child','text':'தமிழ்','style':{'bold':True}})
    assert posts==[]
    assert plan['arguments']['resolved_range']=={'tabId':'child','startIndex':4,'endIndex':9}
    operations.enqueue(plan)
    receipt=operations.execute(plan,lambda:None)
    assert receipt.source=='Google Docs'
    assert posts[0]['requests'][0]['updateTextStyle']['fields']=='bold'
    assert not state['tabs'][0]['documentTab']['body']['content'][0]['paragraph']['elements'][0]['textRun']['textStyle']
    with pytest.raises(GoogleServiceError):operations.execute(plan,lambda:None)
    assert len(posts)==1


@pytest.mark.parametrize('failure',['drop_style','change_other_tab'])
def test_failed_readback_is_uncertain_and_never_retried(document_api,failure):
    operations,state,posts,mode=document_api
    plan=operations.prepare('format_document',{'id':'doc','tab_id':'child','text':'Heading','style':{'italic':True}})
    operations.enqueue(plan);mode[failure]=True
    with pytest.raises(GoogleServiceError):operations.execute(plan,lambda:None)
    with operations.store.connect() as db:
        assert db.execute('SELECT status FROM jobs WHERE id=?',(plan['id'],)).fetchone()[0]=='outcome unknown'
    with pytest.raises(GoogleServiceError):operations.execute(plan,lambda:None)
    assert len(posts)==1


def test_changed_revision_refuses_formatting_before_write(document_api):
    operations,state,posts,mode=document_api
    plan=operations.prepare('format_document',{'id':'doc','tab_id':'child','text':'Heading','style':{'underline':True}})
    operations.enqueue(plan);state['revisionId']='competing-edit'
    with pytest.raises(GoogleServiceError):operations.execute(plan,lambda:None)
    assert posts==[]


@pytest.mark.parametrize('style',[{'fontSize':12},{'bold':'yes'},{}, {'bold':1}])
def test_unsupported_or_non_boolean_formatting_is_refused(document_api,style):
    operations,state,posts,mode=document_api
    with pytest.raises(ValueError):
        operations.prepare('format_document',{'id':'doc','tab_id':'child','text':'Heading','style':style})
    assert posts==[]


def test_selected_tab_replacement_preserves_other_tab(document_api):
    operations,state,posts,mode=document_api
    plan=operations.prepare('update_document',{'id':'doc','tab_ids':['child'],'old':'Heading','new':'Title'})
    operations.enqueue(plan);operations.execute(plan,lambda:None)
    assert posts[0]['requests'][0]['replaceAllText']['tabsCriteria']=={'tabIds':['child']}
    assert 'Heading' in state['tabs'][0]['documentTab']['body']['content'][0]['paragraph']['elements'][0]['textRun']['content']


def test_formatting_voice_proposals_are_inert_in_three_languages():
    for prefix in ('format document','document format pannu','ஆவண வடிவம்'):
        proposal=parse(prefix+' doc tab child text "தமிழ்" bold on')
        assert proposal['mode']=='write'
        assert proposal['kind']=='format_document'
        assert proposal['arguments']['style']=={'bold':True}


def test_omitted_inherited_style_cannot_verify_a_requested_reset(document_api):
    operations,state,posts,mode=document_api
    plan=operations.prepare('format_document',{'id':'doc','tab_id':'child','text':'Heading','style':{'bold':False}})
    operations.enqueue(plan);mode['drop_style']=True
    # An omitted property may inherit True from a named style; it is not evidence of False.
    with pytest.raises(GoogleServiceError,match='formatting readback differs'):
        operations.execute(plan,lambda:None)
    with operations.store.connect() as db:
        assert db.execute('SELECT status FROM jobs WHERE id=?',(plan['id'],)).fetchone()[0]=='outcome unknown'
    assert len(posts)==1
