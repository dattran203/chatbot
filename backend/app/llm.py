from __future__ import annotations

import os
from typing import Optional, Iterable

import google.generativeai as genai

from .config import Settings


class LLMClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        provider = settings.MODEL_PROVIDER.lower()
        self.provider = provider

        if provider == "gemini":
            if not settings.GEMINI_API_KEY:
                raise RuntimeError("GEMINI_API_KEY is not set")
            genai.configure(api_key=settings.GEMINI_API_KEY)
            self.gemini_model = genai.GenerativeModel(settings.GEMINI_MODEL)
        else:
            raise ValueError("MODEL_PROVIDER must be 'gemini'")

    @staticmethod
    def build_prompt(question: str, context: str) -> str:
        system = (
            "Bạn là một trợ lý AI chuyên về Sổ tay sinh viên của Trường ĐH Giao thông vận tải." 

            "Hãy sử dụng thông tin từ các đoạn văn bản sau để trả lời câu hỏi. Nếu thông tin không có trong các đoạn văn bản được cung cấp, hãy:"

            "1. Suy luận từ thông tin có sẵn"
            "2. Kết nối các thông tin liên quan"
            "3. Đưa ra hướng dẫn chung dựa trên quy định thông thường"
            "4. Nếu thực sự không có thông tin, hãy nói rõ và gợi ý liên hệ phòng ban liên quan"

            "Context: {context}"

            "Câu hỏi: {question}"

            "Lịch sử chat: {chat_history}"

            "Trả lời bằng tiếng Việt một cách rõ ràng, chi tiết và hữu ích:"
        )
        return f"{system}\n\nContext:\n{context}\n\nQuestion: {question}\nAnswer:"

    def generate(self, prompt: str) -> str:
        if self.provider == "gemini":
            response = self.gemini_model.generate_content(prompt)
            return response.text or ""
        else:
            raise ValueError(f"Unsupported provider: {self.provider}")

    def stream_generate(self, prompt: str) -> Iterable[str]:
        if self.provider == "gemini":
            stream = self.gemini_model.generate_content(prompt, stream=True)
            for chunk in stream:
                if hasattr(chunk, "text") and chunk.text:
                    yield chunk.text
        else:
            raise ValueError(f"Unsupported provider: {self.provider}")


