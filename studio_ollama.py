"""Provider configuration and test endpoints for Studio."""
import os
from typing import Literal

from pydantic import Field

import local_providers
import ollama_inference as inference
import writing_patterns


class Test(inference.Strict):
    kind: Literal["connection", "text", "image"]
    role: Literal["planning", "writing", "vision"] = "planning"


class CreativeText(inference.Strict):
    text: str = Field(min_length=1, max_length=12000)
    task: Literal["scriptwriting", "brainstorming", "refinement", "humanize"]


class PatternCheck(inference.Strict):
    text: str = Field(min_length=1, max_length=12000)


class TestAnswer(inference.Strict):
    answer: Literal[12]


def register(app, local_project):
    @app.get("/api/providers/ollama/configuration")
    def configuration():
        return {"settings": inference.settings(), "defaults": inference.Settings(), "profiles": inference.PRESETS,
                "provider": local_providers.status("ollama"), "gpu": inference.gpu_memory(),
                "opted_in": os.getenv("STUDIO_LOCAL_INFERENCE") == "1", "registry": list(inference.catalog().values())}

    @app.put("/api/providers/ollama/configuration")
    def configure(config: inference.Settings):
        for role, name in (("completion", config.planning_model), ("completion", config.writing_model), ("vision", config.vision_model)):
            candidate = inference.catalog().get(name)
            if not candidate or role not in candidate["capabilities"]:
                raise ValueError("Choose a reviewed model that supports the selected role")
        inference.save_settings(config)
        return config

    @app.post("/api/providers/ollama/test")
    def test(body: Test):
        if body.kind == "connection":
            provider = local_providers.status("ollama")
            return {"connection": provider, "gpu": inference.gpu_memory()}
        config = inference.settings()
        model = getattr(config, ("vision" if body.kind == "image" else body.role) + "_model")
        if body.kind == "image":
            result = inference.chat(model, "reference", "Name the solid color in the image in one word.",
                                    config=config, images=[inference.color_sample(16, 40, 244)])
            if "blue" not in result["text"].lower():
                raise ValueError("The vision model did not identify the blue test image")
            return result
        return inference.chat(model, "recommendations", "Compute 7 + 5. Return a JSON object with integer field answer.",
                              config=config, schema=TestAnswer)

    @app.get("/api/providers/ollama/history")
    def history():
        return inference.history()

    @app.post("/api/writing/patterns")
    def writing_check(body: PatternCheck):
        """Local, deterministic pattern findings; no model is used."""
        return {"findings": writing_patterns.check(body.text), "source": "Patterns adapted from blader/humanizer (MIT)"}

    @app.post("/api/projects/{slug}/creative-text")
    def creative_text(slug: str, body: CreativeText):
        local_project(slug)
        config = inference.settings()
        if body.task == "humanize":
            chat = lambda *args, **kwargs: inference.chat(*args, schema=inference.RefinedDraft, **kwargs)
            return writing_patterns.humanize(chat, config.writing_model, body.text, config=config, project=slug)
        if body.task == "refinement":
            return inference.refine(config.writing_model, body.text, config=config, project=slug)
        directive = {"scriptwriting": "Write a production-ready script from this brief. Use a clear opening, body and conclusion.",
                     "brainstorming": "Propose three clearly distinct ideas for this brief and explain each concisely."}[body.task]
        return inference.chat(config.writing_model, body.task, directive + "\n\n" + body.text, config=config, project=slug)
