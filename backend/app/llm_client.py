import requests
import json
import traceback
from .config import API_BASE_URL, API_KEY

class ApiClient:
    def __init__(self):
        print("使用 API 调用模式")
        self.api_base_url = API_BASE_URL
        self.api_key = API_KEY
        print(f"API基础URL: {self.api_base_url}")
        print(f"API密钥状态: {'已配置' if self.api_key else '未配置'}")
        
        # 检测API提供商
        if "dashscope" in self.api_base_url:
            self.provider = "aliyun"
        elif "siliconflow" in self.api_base_url:
            self.provider = "siliconflow"
        elif "openai" in self.api_base_url.lower():
            self.provider = "openai"
        else:
            self.provider = "default"
        print(f"API提供商: {self.provider}")

    def _get_model_name(self):
        """获取当前提供商对应的模型名称"""
        if self.provider == "aliyun":
            return "qwen3.6-plus"
        elif self.provider == "siliconflow":
            return "Qwen/Qwen3-8B"
        elif self.provider == "openai":
            return "gpt-4o-mini"
        else:
            # Default fallback to qwen-plus which has long context
            return "qwen3.6-plus"

    def generate(self, prompt: str, max_new_tokens=4096):
        headers = {
            "Content-Type": "application/json",
        }
        
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        model_name = self._get_model_name()

        data = {
            "model": model_name,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "max_tokens": max_new_tokens,
            "temperature": 0.7,
            "top_p": 0.9
        }

        try:
            response = requests.post(
                f"{self.api_base_url}/chat/completions",
                headers=headers,
                data=json.dumps(data),
                timeout=120
            )
            
            response.raise_for_status()
            result = response.json()
            return result.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
            
        except requests.exceptions.HTTPError as e:
            return f"API调用失败: HTTP {response.status_code} - {response.text[:200]}"
        except Exception as e:
            traceback.print_exc()
            return "抱歉，当前服务暂时不可用，请稍后重试。"