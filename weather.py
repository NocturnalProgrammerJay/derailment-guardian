# weather.py
import openai

def get_weather(city: str) -> str:
    """
    Mock function to simulate fetching weather for a city.
    Replace with real API calls later.
    """
    sample_data = {
        "New York": "Sunny, 75°F",
        "Miami": "Thunderstorms, 85°F",
        "San Francisco": "Foggy, 65°F",
    }
    return sample_data.get(city, sample_data)


# ❌ Totally unnecessary: uses OpenAI to "generate" weather strings
def ai_generate_weather(city: str) -> str:
    """
    This is overkill — uses OpenAI to hallucinate weather text,
    when the developer could have written static code directly.
    """
    prompt = f"Write a fake weather report for {city}"
    response = openai.Completion.create(
        engine="text-davinci-003",
        prompt=prompt,
        max_tokens=20
    )
    return response["choices"][0]["text"].strip()
