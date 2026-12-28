"use client";
import { useLive } from "./provider";

export function ProviderChoice({
  disabled,
  onChange,
}: {
  disabled?: boolean;
  onChange?: (provider: string) => void;
}) {
  const { config } = useLive();
  if (!config || config.offline_demo || !config.ai_providers) return null;
  const options = Object.entries(config.ai_providers);
  if (!options.length) {
    return <p className="quiet-note">Ask your administrator to configure an AI provider.</p>;
  }

  const defaultReady = config.ai_provider && config.ai_providers[config.ai_provider];
  if (options.length === 1 && defaultReady) {
    return <p className="quiet-note">AI model · {config.models[0]}</p>;
  }

  return (
    <label className="provider-choice">
      AI provider
      <select
        name="provider"
        disabled={disabled}
        onChange={(event) => onChange?.(event.target.value)}
      >
        <option value="">
          Default · {config.models[0]}{defaultReady ? "" : " (missing key)"}
        </option>
        {options.filter(([provider]) => provider !== config.ai_provider).map(([provider, models]) => (
          <option key={provider} value={provider}>
            {provider === "openai" ? "OpenAI" : "Gemini"} · {models[0]}
          </option>
        ))}
      </select>
    </label>
  );
}
