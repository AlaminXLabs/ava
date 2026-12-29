"""The AI services AVA can use. First the ones the user named, then 15 more (a chosen list)."""

# key, name, base address, default model, where to get a key
NAMED = (
    ("openai", "ChatGPT (OpenAI)", "https://api.openai.com/v1", "gpt-4o-mini", "platform.openai.com/api-keys"),
    ("codex", "Codex (OpenAI coding)", "https://api.openai.com/v1", "gpt-5-codex", "platform.openai.com/api-keys"),
    ("deepseek", "DeepSeek", "https://api.deepseek.com", "deepseek-chat", "platform.deepseek.com"),
    ("xai", "Grok (xAI)", "https://api.x.ai/v1", "grok-4", "console.x.ai"),
    ("gemini", "Gemini (Google)", "https://generativelanguage.googleapis.com/v1beta/openai",
     "gemini-2.5-flash", "aistudio.google.com/apikey"),
    ("perplexity", "Perplexity", "https://api.perplexity.ai", "sonar", "perplexity.ai/settings/api"),
    ("anthropic", "Claude (Anthropic)", "https://api.anthropic.com/v1", "claude-sonnet-5-6",
     "console.anthropic.com"),
    ("openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "openrouter/free", "openrouter.ai/keys"),
)
MORE = (
    ("mistral", "Mistral", "https://api.mistral.ai/v1", "mistral-small-latest", "console.mistral.ai"),
    ("qwen", "Qwen (Alibaba)", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "qwen-plus",
     "modelstudio.console.alibabacloud.com"),
    ("moonshot", "Kimi (Moonshot)", "https://api.moonshot.ai/v1", "", "platform.moonshot.ai"),
    ("zai", "GLM (Z.ai)", "https://api.z.ai/api/paas/v4", "", "z.ai"),
    ("minimax", "MiniMax", "https://api.minimax.io/v1", "", "platform.minimax.io"),
    ("groq", "Groq", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile", "console.groq.com/keys"),
    ("together", "Together AI", "https://api.together.xyz/v1", "", "api.together.ai"),
    ("fireworks", "Fireworks", "https://api.fireworks.ai/inference/v1", "", "fireworks.ai"),
    ("cohere", "Cohere", "https://api.cohere.ai/compatibility/v1", "", "dashboard.cohere.com"),
    ("huggingface", "Hugging Face", "https://router.huggingface.co/v1", "", "huggingface.co/settings/tokens"),
    ("nvidia", "NVIDIA NIM", "https://integrate.api.nvidia.com/v1", "", "build.nvidia.com"),
    ("cerebras", "Cerebras", "https://api.cerebras.ai/v1", "", "cloud.cerebras.ai"),
    ("sambanova", "SambaNova", "https://api.sambanova.ai/v1", "", "cloud.sambanova.ai"),
    ("deepinfra", "DeepInfra", "https://api.deepinfra.com/v1/openai", "", "deepinfra.com"),
    ("github", "GitHub Models", "https://models.github.ai/inference", "openai/gpt-4o-mini",
     "github.com/settings/tokens"),
)
EVERY = NAMED + MORE


def presets():
    """For providers/pool.py: type -> (address, model name hints)."""
    hints = {"openrouter": (), "groq": ("llama-3.3-70b",), "gemini": ("flash",), "mistral": ("small",),
             "deepseek": ("chat",), "cerebras": ("llama",), "openai": ("mini",), "nvidia": ("nemotron",),
             "together": ("llama",), "xai": ("grok",), "codex": ("codex",), "anthropic": ("sonnet",),
             "qwen": ("plus",), "moonshot": ("kimi",), "zai": ("glm",), "perplexity": ("sonar",)}
    out = {key: (base, hints.get(key, ())) for key, _, base, _, _ in EVERY}
    out["custom"] = ("", ())
    return out


def info(key):
    return next((row for row in EVERY if row[0] == key), None)
