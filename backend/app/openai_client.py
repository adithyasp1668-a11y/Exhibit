"""Translate Exhibit tool turns and JSON requests to OpenAI Chat Completions."""
import json
import os

import httpx
from google.genai import types


def messages(contents, instruction):
    result = [{"role": "system", "content": instruction}] if instruction else []
    if isinstance(contents, str):
        return result + [{"role": "user", "content": contents}]
    for turn in contents:
        calls = []
        text = []
        for part in turn.parts:
            if part.function_response:
                response = part.function_response
                result.append({"role": "tool", "tool_call_id": response.id,
                               "content": json.dumps(response.response)})
            elif part.function_call:
                call = part.function_call
                calls.append({"id": call.id, "type": "function",
                              "function": {"name": call.name, "arguments": json.dumps(call.args)}})
            elif part.text and not part.thought:
                text.append(part.text)
        if text or calls:
            message = {"role": "assistant" if turn.role == "model" else "user",
                       "content": "\n".join(text)}
            if calls:
                message["tool_calls"] = calls
            result.append(message)
    return result


def generate(model, contents, config):
    config = config or types.GenerateContentConfig()
    instruction = config.system_instruction or ""
    payload = {"model": model, "store": False}
    if model.startswith("gpt-6"):
        # Chat Completions only allows function tools on GPT-6 with reasoning off.
        payload["reasoning_effort"] = "none"
    elif config.temperature is not None:
        payload["temperature"] = config.temperature
    if config.response_mime_type == "application/json":
        payload["response_format"] = {"type": "json_object"}
        payload["max_completion_tokens"] = 4096
        instruction += "\nReturn JSON only."
        if config.response_schema:
            instruction += " Follow this schema: " + json.dumps(config.response_schema.model_json_schema())
    payload["messages"] = messages(contents, instruction)
    if config.tools:
        payload["tools"] = [
            {"type": "function", "function": fn.model_dump(exclude_none=True, mode="json")}
            for tool in config.tools for fn in tool.function_declarations
        ]
        for tool in payload["tools"]:
            params = tool["function"].get("parameters")
            if params:
                params["type"] = "object"
                for prop in params.get("properties", {}).values():
                    prop["type"] = prop["type"].lower()
    response = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
        json=payload, timeout=float(os.getenv("OPENAI_TIMEOUT_S", "40")),
    )
    if response.is_error:
        response.raise_for_status()
    data = response.json()
    choice = data["choices"][0]
    message = choice["message"]
    if message.get("refusal") or choice["finish_reason"] not in ("stop", "tool_calls"):
        raise ValueError("Incomplete OpenAI response")
    parts = []
    if message.get("content"):
        parts.append(types.Part(text=message["content"]))
    for call in message.get("tool_calls", []):
        fn = call["function"]
        parts.append(types.Part(function_call=types.FunctionCall(
            id=call["id"], name=fn["name"], args=json.loads(fn["arguments"]))))
    usage = data["usage"]
    return types.GenerateContentResponse(
        model_version=data["model"],
        candidates=[types.Candidate(content=types.Content(role="model", parts=parts))],
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=usage["prompt_tokens"], total_token_count=usage["total_tokens"]),
    )
