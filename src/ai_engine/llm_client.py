
import os

from dotenv import load_dotenv
from google import genai
from google.genai import types


# Load environment variables from the project's .env file.
load_dotenv()


class GeminiClientError(Exception):
    """Raised when Gemini API configuration or requests fail."""


def create_gemini_client():
    """
    Create and return an authenticated Gemini API client.
    """

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise GeminiClientError(
            "GEMINI_API_KEY is missing. "
            "Please check your .env file."
        )

    try:
        return genai.Client(api_key=api_key)

    except Exception as exc:
        raise GeminiClientError(
            f"Could not initialize Gemini client: {exc}"
        ) from exc


def generate_text(
    prompt,
    system_instruction=None,
    max_output_tokens=512
):
    """
    Send a text prompt to Gemini and return its response.

    Args:
        prompt (str): User prompt.
        system_instruction (str, optional): Instructions for the model.
        max_output_tokens (int): Maximum response length.

    Returns:
        str: Generated response text.
    """

    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Prompt cannot be empty.")

    if not isinstance(max_output_tokens, int) or max_output_tokens < 1:
        raise ValueError("max_output_tokens must be a positive integer.")

    model_name = os.getenv(
        "GEMINI_MODEL",
        "gemini-3.1-flash-lite"
    )

    client = create_gemini_client()

    config_options = {
        "max_output_tokens": max_output_tokens
    }

    if system_instruction:
        config_options["system_instruction"] = system_instruction

    try:
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(**config_options)
        )

        generated_text = response.text

        if not generated_text:
            raise GeminiClientError(
                "Gemini returned an empty response. "
                "Try again or check the model's response."
            )

        return generated_text.strip()

    except GeminiClientError:
        raise

    except Exception as exc:
        error_message = str(exc)

        if "429" in error_message:
            message = (
                "Gemini API rate limit or quota exceeded. "
                "Check your free-tier usage in Google AI Studio."
            )

        elif "401" in error_message or "403" in error_message:
            message = (
                "Gemini authentication or permission failed. "
                "Check your API key and project configuration."
            )

        elif "404" in error_message:
            message = (
                f"Gemini model '{model_name}' was not found "
                "or is unavailable to this API project."
            )

        else:
            message = f"Gemini API request failed: {error_message}"

        raise GeminiClientError(message) from exc

    finally:
        client.close()
