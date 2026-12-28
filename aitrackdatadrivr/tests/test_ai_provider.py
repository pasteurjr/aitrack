from types import SimpleNamespace
import json

import httpx
from openai import OpenAI
import pytest

from server.ai_provider import (
    AnthropicDecisionProvider,
    CLAUDE_CODE_BASE_URL,
    CLAUDE_CODE_PROVIDER,
    CLAUDE_CODE_TIMEOUT_SECONDS,
    DecisionRequest,
    DeterministicDecisionProvider,
    DeepSeekDecisionProvider,
    OpenAIDecisionProvider,
    ProviderConfigurationError,
    ProviderError,
    ProviderResponseError,
    ProviderTruncatedResponse,
    create_provider,
)
from server.agent_decision_schema import SCHEMA_VERSION


def decision():
    return {
        'schema_version': SCHEMA_VERSION,
        'classification': 'attention',
        'confidence': 0.7,
        'summary': 'Veículo requer acompanhamento por evidência recente.',
        'risk': {'level': 'medium', 'score': 45, 'rationale': 'Há uma anomalia ainda não confirmada.'},
        'evidence': [{
            'source': 'tracker', 'type': 'offline', 'ref': 'episode:1',
            'summary': 'Telemetria interrompida acima do esperado.',
        }],
        'proposed_actions': [{
            'type': 'monitor', 'priority': 'normal',
            'rationale': 'Aguardar nova leitura antes de escalar.', 'requires_approval': False,
        }],
        'human_review': {'required': False, 'reason': 'Risco médio em observação.'},
    }


def request(model='configured-model'):
    return DecisionRequest(
        model=model, instructions='Atue como monitor veicular responsável.',
        input={'incident_id': 1}, context={'events': [1]}, max_output_tokens=1000,
        temperature=0.1, timeout_seconds=20, correlation_id='incident-1',
    )


def test_deterministic_provider_validates_same_contract_without_external_call():
    result = DeterministicDecisionProvider(decision()).generate_decision(request())
    assert result.provider == 'deterministic-test'
    assert result.model == 'configured-model'
    assert result.input_tokens == 0 and result.output_tokens == 0
    assert len(result.decision_sha256) == 64


def test_anthropic_adapter_uses_configured_model_and_normalizes_usage():
    calls = []
    response = SimpleNamespace(
        id='msg-1', content=[SimpleNamespace(type='text', text=json.dumps(decision()))],
        usage=SimpleNamespace(input_tokens=123, output_tokens=45),
    )
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: calls.append(kwargs) or response))
    result = AnthropicDecisionProvider('secret', client).generate_decision(request('claude-configured'))
    assert calls[0]['model'] == 'claude-configured'
    assert calls[0]['timeout'] == 20
    assert 'proposed_actions' in calls[0]['messages'][0]['content']
    assert result.provider_request_id == 'msg-1'
    assert (result.input_tokens, result.output_tokens) == (123, 45)


def test_openai_adapter_uses_responses_api_configured_model_and_no_storage():
    calls = []
    response = SimpleNamespace(
        id='resp-1', output_text=json.dumps(decision()),
        usage=SimpleNamespace(input_tokens=50, output_tokens=20),
    )
    client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: calls.append(kwargs) or response))
    result = OpenAIDecisionProvider('secret', client).generate_decision(request('gpt-configured'))
    assert calls[0]['model'] == 'gpt-configured'
    assert calls[0]['store'] is False
    assert calls[0]['timeout'] == 20
    assert result.provider == 'openai' and result.provider_request_id == 'resp-1'


@pytest.mark.parametrize('adapter', ['anthropic', 'openai', 'deepseek', CLAUDE_CODE_PROVIDER])
def test_factory_requires_secret_and_never_falls_back(adapter):
    with pytest.raises(ProviderConfigurationError):
        create_provider(adapter, {})


def test_factory_rejects_unknown_provider():
    with pytest.raises(ProviderConfigurationError, match='não suportado'):
        create_provider('unsupported', {})


@pytest.mark.parametrize('provider_class', [AnthropicDecisionProvider, OpenAIDecisionProvider])
def test_adapter_rejects_non_json_or_contract_violation(provider_class):
    if provider_class is AnthropicDecisionProvider:
        response = SimpleNamespace(
            id='bad', content=[SimpleNamespace(type='text', text='não é json')],
            usage=SimpleNamespace(input_tokens=1, output_tokens=1),
        )
        client = SimpleNamespace(messages=SimpleNamespace(create=lambda **_kwargs: response))
    else:
        response = SimpleNamespace(
            id='bad', output_text='{}', usage=SimpleNamespace(input_tokens=1, output_tokens=1),
        )
        client = SimpleNamespace(responses=SimpleNamespace(create=lambda **_kwargs: response))
    with pytest.raises(ProviderResponseError):
        provider_class('secret', client).generate_decision(request())


def test_prompt_does_not_claim_actions_were_executed():
    calls = []
    response = SimpleNamespace(
        id='msg', content=[SimpleNamespace(type='text', text=json.dumps(decision()))],
        usage=SimpleNamespace(input_tokens=1, output_tokens=1),
    )
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: calls.append(kwargs) or response))
    AnthropicDecisionProvider('secret', client).generate_decision(request())
    prompt = calls[0]['messages'][0]['content']
    assert 'Não afirme que uma ação foi executada' in prompt
    assert 'incident_id' in prompt


def test_sonnet_55_omits_unsupported_temperature_and_limits_upfront_thinking():
    calls = []
    response = SimpleNamespace(id='sonnet-55', model='claude-sonnet-5-5',
        content=[SimpleNamespace(type='text', text=json.dumps(decision()))], usage=None)
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: calls.append(kwargs) or response))
    result = AnthropicDecisionProvider('secret', client).generate_decision(request('claude-sonnet-5-5'))
    assert 'temperature' not in calls[0]
    assert calls[0]['extra_body'] == {'thinking': {'type': 'between_tools'}, 'output_config': {'effort': 'low'}}
    assert result.model == 'claude-sonnet-5-5'


def deepseek_client(content=None, finish_reason='stop'):
    calls = []
    response = SimpleNamespace(id='deepseek-request', model='deepseek-flash',
        choices=[SimpleNamespace(finish_reason=finish_reason, message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=120, completion_tokens=80))
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **kwargs: calls.append(kwargs) or response)))
    return client, calls


def test_deepseek_chat_normalizes_usage_and_requires_json_without_thinking():
    client, calls = deepseek_client(json.dumps(decision()))
    provider = create_provider('deepseek', {'DEEPSEEK_API_KEY': 'secret'}, client)
    result = provider.generate_decision(request('deepseek-flash'))
    assert calls[0]['model'] == 'deepseek-flash'
    assert calls[0]['response_format'] == {'type': 'json_object'}
    assert calls[0]['extra_body'] == {'thinking': {'type': 'disabled'}}
    assert calls[0]['timeout'] == 20 and calls[0]['max_tokens'] == 1000
    assert 'proposed_actions' in calls[0]['messages'][1]['content']
    assert result.provider == 'deepseek' and result.provider_request_id == 'deepseek-request'
    assert (result.input_tokens, result.output_tokens) == (120, 80)


@pytest.mark.parametrize(('content', 'stop'), [('{}', 'stop'), ('not-json', 'stop'), (' ', 'stop'), (None, 'stop'), ('{}', 'length')])
def test_deepseek_rejects_empty_invalid_and_truncated_decisions(content, stop):
    client, _ = deepseek_client(content, stop)
    with pytest.raises(ProviderResponseError):
        DeepSeekDecisionProvider('secret', client).generate_decision(request('deepseek-flash'))


def test_deepseek_does_not_send_key_to_an_untrusted_endpoint():
    with pytest.raises(ProviderConfigurationError, match='Endpoint'):
        create_provider('deepseek', {'DEEPSEEK_API_KEY': 'secret', 'DEEPSEEK_BASE_URL': 'https://untrusted.invalid'})


@pytest.fixture
def claude_transport(monkeypatch):
    import openai

    calls, replies = [], []
    factory = OpenAI

    def handle(req):
        calls.append(req)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def client(**kwargs):
        assert kwargs['timeout'] == CLAUDE_CODE_TIMEOUT_SECONDS
        assert kwargs['max_retries'] == 2
        assert not kwargs['http_client'].follow_redirects
        kwargs['http_client'].close()
        kwargs['http_client'] = httpx.Client(transport=httpx.MockTransport(handle))
        return factory(**kwargs)

    monkeypatch.setattr(openai, 'OpenAI', client)
    monkeypatch.setattr('openai._base_client.time.sleep', lambda _seconds: None)
    provider = create_provider(CLAUDE_CODE_PROVIDER, {
        'CLAUDE_API_KEY': 'test-only',
        'CLAUDE_API_BASE_URL': CLAUDE_CODE_BASE_URL,
        'CLAUDE_API_MODEL': 'claude-opus-5-6',
        'CLAUDE_API_REASONING_EFFORT': 'xhigh',
    })
    yield provider, calls, replies
    provider.client.close()


def claude_response(finish_reason='stop'):
    return httpx.Response(200, json={
        'id': 'claude-test', 'created': 1, 'object': 'chat.completion',
        'model': 'claude-opus-5-6',
        'choices': [{'index': 0, 'finish_reason': finish_reason,
                     'message': {'role': 'assistant', 'content': json.dumps(decision())}}],
        'usage': {'prompt_tokens': 42, 'completion_tokens': 30, 'total_tokens': 72},
    })


def test_claude_code_retries_network_and_5xx_and_normalizes_complete_decision(claude_transport):
    provider, calls, replies = claude_transport
    replies.extend([httpx.ConnectError('test connection'), httpx.Response(503), claude_response()])
    result = provider.generate_decision(request(''))
    assert len(calls) == 3
    assert str(calls[-1].url) == f'{CLAUDE_CODE_BASE_URL}/chat/completions'
    assert calls[-1].headers['Authorization'] == 'Bearer test-only'
    body = json.loads(calls[-1].content)
    assert body['model'] == 'claude-opus-5-6' and body['reasoning_effort'] == 'xhigh'
    assert 'tools' not in body and 'response_format' not in body
    assert result.http_status == 200 and result.finish_reason == 'stop'
    assert (result.input_tokens, result.output_tokens) == (42, 30)
    assert result.decision == decision()


def test_claude_code_discards_truncated_response_without_retry(claude_transport):
    provider, calls, replies = claude_transport
    replies.append(claude_response('length'))
    with pytest.raises(ProviderTruncatedResponse, match='incompleta'):
        provider.generate_decision(request('claude-sonnet-5-6'))
    assert len(calls) == 1
    assert json.loads(calls[0].content)['model'] == 'claude-sonnet-5-6'


def test_claude_code_does_not_retry_bad_token(claude_transport):
    provider, calls, replies = claude_transport
    replies.append(httpx.Response(401, json={'error': {'message': 'secret response body'}}))
    with pytest.raises(ProviderError, match='^Claude Code API retornou HTTP 401$'):
        provider.generate_decision(request())
    assert len(calls) == 1


def test_claude_code_refuses_unapproved_url():
    with pytest.raises(ProviderConfigurationError, match='BASE_URL'):
        create_provider(CLAUDE_CODE_PROVIDER, {
            'CLAUDE_API_KEY': 'test-only', 'CLAUDE_API_BASE_URL': 'http://localhost:11235/v1',
        })


def test_claude_code_geofence_review_refuses_synchronous_analysis(monkeypatch):
    from server import geofence_review_agents

    monkeypatch.setattr(geofence_review_agents, 'review_and_agents', lambda *_args: (
        {'id': 7}, [{'agent_key': 'test-agent', 'provider_code': CLAUDE_CODE_PROVIDER}],
    ))
    monkeypatch.setattr(geofence_review_agents, 'get_connection', lambda: pytest.fail('análise síncrona'))
    with pytest.raises(ValueError, match='segundo plano'):
        geofence_review_agents.analyze_review(7, 'test-agent')


def test_external_ai_in_simulation_requires_explicit_opt_in(monkeypatch):
    from server import agent_analysis_worker as worker
    calls = []
    marker = object()
    monkeypatch.setattr(worker, 'resilient_provider', lambda config: calls.append(config) or marker)
    monkeypatch.setenv('AITRACK_EXTERNAL_AI_IN_SIMULATION', '0')
    assert worker.simulation_provider({'provider_code': 'deepseek'}).provider_code == 'deepseek'
    assert calls == []
    monkeypatch.setenv('AITRACK_EXTERNAL_AI_IN_SIMULATION', '1')
    assert worker.simulation_provider({'provider_code': 'deepseek'}) is marker
    assert calls == [{'provider_code': 'deepseek'}]
    assert worker.simulation_provider({'provider_code': 'simulation-rules'}).provider_code == 'simulation-rules'
