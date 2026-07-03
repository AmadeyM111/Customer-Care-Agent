from __future__ import annotations
from langfuse import observe, propagate_attributes
from functools import wraps
from contextlib import nullcontext
from dotenv import load_dotenv

from .client import PROJECT_NAME, langfuse
from .prompt_kit import promptstore

load_dotenv()

def _pick_mapping(args, kwargs):
    for value in args:
        if isinstance(value, dict):
            return value
    for value in kwargs.values():
        if isinstance(value, dict):
            return value
    return None

def span(as_type="span", name=None, in_keys=(), out_keys=(), prompt_name=None):
    def deco(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            state = _pick_mapping(args, kwargs)
            prompt_obj = None
            if as_type == "generation" and prompt_name is not None:
                try:
                    p = promptstore[prompt_name]
                    if p.lf_raw is not None:
                        prompt_obj = p.lf_raw
                except Exception:
                    prompt_obj = None

            with langfuse.start_as_current_observation(
                as_type=as_type, 
                name=name or fn.__name__,
                prompt=prompt_obj if prompt_obj is not None else None,
                ) as obs:

                if in_keys:
                    if state:
                        if len(in_keys) == 1:
                            obs.update(input=state.get(in_keys[0]))
                        else:
                            obs.update(input={key: state.get(key) for key in in_keys})
                else:
                    # Если не указаны in_keys, логируем первый аргумент как есть
                    if args:
                        obs.update(input=args[0] if len(args) == 1 else args)

                result = fn(*args, **kwargs)

                # Обработка output
                if out_keys:
                    if isinstance(result, dict):
                        if len(out_keys) == 1:
                            obs.update(output=result.get(out_keys[0]))
                        else:
                            obs.update(output={key: result.get(key) for key in out_keys})
                else:
                    # Если не указаны out_keys, логируем результат как есть
                    if result is not None:
                        obs.update(output=result)

                return result

        return wrapped

    return deco



def root(
    name: str | None = PROJECT_NAME,
    get_user_id=lambda *a, **k: k.get("user_id"),
    get_session_id=lambda *a, **k: k.get("session_id"),
    static_tags: list[str] | None = None,
    static_metadata: dict | None = None,
    version: str | None = None,
):
    """
    Декоратор для корневой функции пайплайна.

    Ожидаем, что в аргументах функции будут user_id и session_id
    (или свои геттеры через get_user_id/get_session_id).
    Внутри:
      - создаёт trace (@observe)
      - вешает propagate_attributes(...) на весь пайплайн

    Для LangChain / graph.invoke без этого декоратора используйте config из
    langfuse_invoke_config(callbacks) (run_name → имя трейса в CallbackHandler).
    """
    static_tags = static_tags or []
    static_metadata = static_metadata or {}

    def deco(fn):
        # через observe создаём trace + root-observation
        @observe(name=name or fn.__name__)
        @wraps(fn)
        def wrapped(*args, **kwargs):
            user_id = get_user_id(*args, **kwargs)
            session_id = get_session_id(*args, **kwargs)

            # собираем всё, что хотим прокинуть
            propagate_kwargs = {
                "metadata": static_metadata,
                "tags": static_tags,
            }
            if user_id is not None:
                propagate_kwargs["user_id"] = user_id
            if session_id is not None:
                propagate_kwargs["session_id"] = session_id
            if version is not None:
                propagate_kwargs["version"] = version

            # если нечего прокидывать — просто пустой контекст
            ctx = (
                propagate_attributes(**propagate_kwargs)
                if propagate_kwargs
                else nullcontext()
            )

            with ctx:
                result = fn(*args, **kwargs)
                return result

        return wrapped

    return deco


