"""Interface de provedor de IA sem acoplamento do domínio a SDK externo."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Dict, Mapping, Optional, Protocol

from .agent_decision_schema import canonical_decision


SCHEMA_PATH = (
    Path(__file__).resolve().parents[1]
    / 'schemas'
    / 'vehicle_monitoring_decision_v1.json'
)
CLAUDE_CODE_PROVIDER = 'claude_code_api'
CLAUDE_CODE_BASE_URL = 'https://camerascasas.no-ip.info:4443/v1'
CLAUDE_CODE_DEFAULT_MODEL = 'claude-opus-5-6'
CLAUDE_CODE_TIMEOUT_SECONDS = 2400
CLAUDE_CODE_RETRIES = 2
# A reserva cobre todas as tentativas de rede, o backoff e a gravação da decisão.
CLAUDE_CODE_LEASE_SECONDS = CLAUDE_CODE_TIMEOUT_SECONDS * (CLAUDE_CODE_RETRIES + 1) + 180


class ProviderError(RuntimeError):
    code = 'AI_PROVIDER_ERROR'


class ProviderConfigurationError(ProviderError):
    code = 'AI_PROVIDER_CONFIGURATION_ERROR'


class ProviderResponseError(ProviderError):
    code = 'AI_PROVIDER_INVALID_RESPONSE'


class ProviderTruncatedResponse(ProviderResponseError):
    code = 'AI_PROVIDER_RESPONSE_TRUNCATED'


@dataclass(frozen=True)
class DecisionRequest:
    model: str
    instructions: str
    input: Dict
    context: Dict
    max_output_tokens: int
    temperature: float
    timeout_seconds: int
    correlation_id: str


@dataclass(frozen=True)
class DecisionResult:
    provider: str
    model: str
    provider_request_id: Optional[str]
    decision: Dict
    canonical_json: str
    decision_sha256: str
    input_tokens: Optional[int]
    output_tokens: Optional[int]
    cost_usd: Optional[float] = None
    fallback_used: bool = False
    fallback_reason: Optional[str] = None
    primary_provider: Optional[str] = None
    http_status: Optional[int] = None
    finish_reason: Optional[str] = None


class DecisionProvider(Protocol):
    provider_code: str

    def generate_decision(self, request: DecisionRequest) -> DecisionResult:
        ...


def _schema_prompt(request: DecisionRequest) -> str:
    schema = SCHEMA_PATH.read_text(encoding='utf-8')
    payload = json.dumps(
        {'input': request.input, 'context': request.context},
        ensure_ascii=False, separators=(',', ':'), sort_keys=True,
    )
    return (
        "Responda exclusivamente com um objeto JSON válido, sem markdown. "
        "Não afirme que uma ação foi executada; preencha apenas proposed_actions.\n"
        f"JSON Schema obrigatório:\n{schema}\n"
        f"Dados da análise:\n{payload}"
    )


def _validated_result(provider: str, request: DecisionRequest, raw_text: str,
                      request_id=None, input_tokens=None, output_tokens=None, resolved_model=None,
                      *, http_status=None, finish_reason=None):
    try:
        value = json.loads(raw_text)
        canonical, digest = canonical_decision(value)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProviderResponseError(f'Resposta de {provider} não atende ao contrato v1') from exc
    return DecisionResult(
        provider=provider, model=resolved_model or request.model, provider_request_id=request_id,
        decision=value, canonical_json=canonical, decision_sha256=digest,
        input_tokens=input_tokens, output_tokens=output_tokens,
        http_status=http_status, finish_reason=finish_reason,
    )


class AnthropicDecisionProvider:
    provider_code = 'anthropic'

    def __init__(self, api_key: str, client=None):
        if not api_key:
            raise ProviderConfigurationError('ANTHROPIC_API_KEY não configurada')
        if client is None:
            from anthropic import Anthropic
            client = Anthropic(api_key=api_key, max_retries=0)
        self.client = client

    def generate_decision(self, request: DecisionRequest) -> DecisionResult:
        try:
            # Sonnet 5.5 rejeita temperature e usa between_tools para evitar
            # raciocínio inicial nesta triagem curta, conforme sua API oficial.
            parameters = {'temperature': request.temperature}
            if request.model.startswith('claude-sonnet-5-5'):
                parameters = {'extra_body': {
                    'thinking': {'type': 'between_tools'}, 'output_config': {'effort': 'low'},
                }}
            response = self.client.messages.create(
                model=request.model,
                max_tokens=request.max_output_tokens,
                timeout=request.timeout_seconds,
                system=request.instructions,
                messages=[{'role': 'user', 'content': _schema_prompt(request)}],
                **parameters,
            )
            text = ''.join(
                block.text for block in response.content
                if getattr(block, 'type', None) == 'text'
            )
            usage = getattr(response, 'usage', None)
            return _validated_result(
                self.provider_code, request, text, getattr(response, 'id', None),
                getattr(usage, 'input_tokens', None), getattr(usage, 'output_tokens', None),
                getattr(response, 'model', None),
            )
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(f'Falha no provedor {self.provider_code}') from exc


class OpenAIDecisionProvider:
    provider_code = 'openai'

    def __init__(self, api_key: str, client=None):
        if not api_key:
            raise ProviderConfigurationError('OPENAI_API_KEY não configurada')
        if client is None:
            from openai import OpenAI
            client = OpenAI(api_key=api_key)
        self.client = client

    def generate_decision(self, request: DecisionRequest) -> DecisionResult:
        try:
            response = self.client.responses.create(
                model=request.model,
                instructions=request.instructions,
                input=_schema_prompt(request),
                max_output_tokens=request.max_output_tokens,
                temperature=request.temperature,
                timeout=request.timeout_seconds,
                store=False,
            )
            usage = getattr(response, 'usage', None)
            return _validated_result(
                self.provider_code, request, response.output_text,
                getattr(response, 'id', None), getattr(usage, 'input_tokens', None),
                getattr(usage, 'output_tokens', None),
            )
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(f'Falha no provedor {self.provider_code}') from exc


class DeepSeekDecisionProvider:
    """Chat compatível com OpenAI, com JSON e raciocínio inicial desativado."""
    provider_code = 'deepseek'

    def __init__(self, api_key: str, client=None, base_url='https://api.deepseek.com'):
        if not api_key:
            raise ProviderConfigurationError('DEEPSEEK_API_KEY não configurada')
        base_url = base_url.rstrip('/')
        # A chave do provedor só pode ser enviada ao endpoint oficial.
        if base_url not in {'https://api.deepseek.com', 'https://api.deepseek.com/v1'}:
            raise ProviderConfigurationError('Endpoint DeepSeek inválido')
        if client is None:
            from openai import OpenAI
            client = OpenAI(api_key=api_key, base_url=base_url, max_retries=0)
        self.client = client

    def generate_decision(self, request: DecisionRequest) -> DecisionResult:
        try:
            response = self.client.chat.completions.create(
                model=request.model,
                messages=[{'role': 'system', 'content': request.instructions},
                          {'role': 'user', 'content': _schema_prompt(request)}],
                max_tokens=request.max_output_tokens,
                response_format={'type': 'json_object'},
                extra_body={'thinking': {'type': 'disabled'}},
                timeout=request.timeout_seconds,
            )
            if not response.choices or response.choices[0].finish_reason != 'stop':
                raise ProviderResponseError('Resposta DeepSeek incompleta')
            content = response.choices[0].message.content
            if not isinstance(content, str) or not content.strip():
                raise ProviderResponseError('Resposta DeepSeek vazia')
            usage = getattr(response, 'usage', None)
            return _validated_result(
                self.provider_code, request, content, getattr(response, 'id', None),
                getattr(usage, 'prompt_tokens', None), getattr(usage, 'completion_tokens', None),
                getattr(response, 'model', None),
            )
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError('Falha no provedor deepseek') from exc


class DeterministicDecisionProvider:
    """Somente testes; factory exige opt-in explícito para impedir uso silencioso."""
    provider_code = 'deterministic-test'

    def __init__(self, decision: Dict):
        self.decision = decision

    def generate_decision(self, request: DecisionRequest) -> DecisionResult:
        return _validated_result(
            self.provider_code, request,
            json.dumps(self.decision, ensure_ascii=False), 'deterministic-test', 0, 0,
        )


class ClaudeCodeDecisionProvider:
    provider_code = CLAUDE_CODE_PROVIDER

    def __init__(self, api_key, base_url, model, effort, client=None):
        if not api_key:
            raise ProviderConfigurationError('CLAUDE_API_KEY não configurada')
        if base_url.rstrip('/') != CLAUDE_CODE_BASE_URL:
            raise ProviderConfigurationError('CLAUDE_API_BASE_URL inválida')
        if effort not in {'low', 'medium', 'high', 'xhigh', 'max'}:
            raise ProviderConfigurationError('CLAUDE_API_REASONING_EFFORT inválido')
        if client is None:
            from openai import DefaultHttpxClient, OpenAI
            client = OpenAI(
                base_url=CLAUDE_CODE_BASE_URL,
                api_key=api_key,
                timeout=CLAUDE_CODE_TIMEOUT_SECONDS,
                max_retries=CLAUDE_CODE_RETRIES,
                http_client=DefaultHttpxClient(follow_redirects=False),
            )
        self.client = client
        self.model = model
        self.effort = effort

    def generate_decision(self, request: DecisionRequest) -> DecisionResult:
        from openai import APIConnectionError, APIStatusError

        model = request.model or self.model
        try:
            raw = self.client.chat.completions.with_raw_response.create(
                model=model,
                messages=[{'role': 'system', 'content': request.instructions},
                          {'role': 'user', 'content': _schema_prompt(request)}],
                max_tokens=request.max_output_tokens,
                extra_body={'reasoning_effort': self.effort},
            )
            response = raw.parse()
            if not response.choices:
                raise ProviderResponseError('Claude Code API retornou resposta sem escolhas')
            choice = response.choices[0]
            if choice.finish_reason == 'length':
                raise ProviderTruncatedResponse('Claude Code API retornou uma decisão incompleta')
            if choice.finish_reason != 'stop':
                raise ProviderResponseError('Claude Code API não concluiu a decisão')
            usage = response.usage
            return _validated_result(
                self.provider_code, request, choice.message.content, response.id,
                getattr(usage, 'prompt_tokens', None), getattr(usage, 'completion_tokens', None),
                response.model or model, http_status=raw.status_code, finish_reason=choice.finish_reason,
            )
        except ProviderError:
            raise
        except APIStatusError as exc:
            raise ProviderError(f'Claude Code API retornou HTTP {exc.status_code}') from None
        except APIConnectionError:
            raise ProviderError('Claude Code API inacessível antes de resposta HTTP') from None
        except Exception:
            raise ProviderResponseError('Claude Code API retornou uma resposta inválida') from None


def create_provider(provider_code: str, environ: Mapping[str, str] = os.environ,
                    client=None) -> DecisionProvider:
    code = str(provider_code or '').strip().lower()
    if code == 'anthropic':
        return AnthropicDecisionProvider(environ.get('ANTHROPIC_API_KEY', ''), client)
    if code == 'openai':
        return OpenAIDecisionProvider(environ.get('OPENAI_API_KEY', ''), client)
    if code == 'deepseek':
        return DeepSeekDecisionProvider(
            environ.get('DEEPSEEK_API_KEY', ''), client,
            environ.get('DEEPSEEK_BASE_URL') or environ.get('DEEPSEEK_API_BASE') or 'https://api.deepseek.com',
        )
    if code == CLAUDE_CODE_PROVIDER:
        return ClaudeCodeDecisionProvider(
            environ.get('CLAUDE_API_KEY', ''),
            environ.get('CLAUDE_API_BASE_URL', ''),
            environ.get('CLAUDE_API_MODEL') or CLAUDE_CODE_DEFAULT_MODEL,
            environ.get('CLAUDE_API_REASONING_EFFORT', 'medium'),
            client,
        )
    raise ProviderConfigurationError(f'Provedor não suportado: {code or "ausente"}')
