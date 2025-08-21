# backend/llm_service.py

import os
import json
import logging
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI  # Updated import
from langchain_core.exceptions import LangChainException

# Configure logging for the LLM service
logging.getLogger("llm_service").setLevel(logging.INFO)
llm_logger = logging.getLogger("llm_service")

# Load environment variables from .env file in the parent directory
dotenv_path = os.path.join(os.path.dirname(__file__), '..', '.env')
load_dotenv(dotenv_path=dotenv_path)

# Initialize the generative model
try:
    if not os.getenv("GOOGLE_API_KEY"):
        llm_logger.error("GOOGLE_API_KEY environment variable not set. LLM will not be initialized.")
        llm = None
    else:
        llm_logger.info("Initializing Google Generative AI model.")
        llm = ChatGoogleGenerativeAI(model="gemini-1.5-flash-latest", temperature=0.0)
        llm_logger.info("Google Generative AI model initialized successfully.")
except Exception as e:
    llm_logger.error(f"Error initializing Google Generative AI: {e}", exc_info=True)
    llm = None


def get_structured_reference(data_summary: dict):
    """
    Uses an LLM to generate a structured reference JSON object from data summary.

    Args:
        data_summary: Dictionary containing metadata and sample rows.

    Returns:
        A dictionary containing the structured reference under the key "structured_reference",
        or an error message under the key "error".
    """
    llm_logger.info("Attempting to generate structured reference using LLM.")
    if llm is None:
        return {"error": "LLM service not available. Please check API key configuration."}

    metadata = data_summary.get("metadata", {})
    sample_rows = data_summary.get("sample_rows", [])

    if not metadata or not sample_rows:
        return {"error": "Data summary is incomplete."}

    prompt_content = f"""
You are an AI data analyst assistant. Your sole purpose is to analyze dataset metadata and sample rows to generate a structured description of the data in JSON format.
Based on the provided metadata and sample rows, create a JSON array where each object describes a column in the dataset.
Each object must contain:
- `column_name`
- `description`
- `data_type` ('numerical', 'categorical', 'text', or 'datetime')
- `example_values`
- `potential_analyses`

Here is the dataset metadata:
{json.dumps(metadata, indent=2)}

Here are the first few rows of the data:
{json.dumps(sample_rows, indent=2)}

Provide ONLY the JSON array in your response. No markdown or comments.
"""

    messages = [
        SystemMessage(content="Generate a JSON array describing dataset columns. Output ONLY the JSON array."),
        HumanMessage(content=prompt_content),
    ]

    try:
        response = llm.invoke(messages)
        json_string = response.content.strip()

        # Strip markdown if present
        if "```json" in json_string:
            start = json_string.find("```json") + len("```json")
            end = json_string.rfind("```")
            json_string = json_string[start:end].strip()
        elif "```" in json_string:
            start = json_string.find("```") + len("```")
            end = json_string.rfind("```")
            json_string = json_string[start:end].strip()

        structured_reference = json.loads(json_string)

        if not isinstance(structured_reference, list) or not all(isinstance(item, dict) for item in structured_reference):
            return {"error": "LLM response is not a valid list of column dictionaries."}

        return {"structured_reference": structured_reference}

    except json.JSONDecodeError as e:
        llm_logger.error(f"JSON decode error: {e}")
        return {"error": f"Failed to parse LLM response: {e}"}
    except LangChainException as e:
        llm_logger.error(f"LangChain error: {e}", exc_info=True)
        return {"error": f"LLM interaction failed: {e}"}
    except Exception as e:
        llm_logger.error(f"Unexpected error: {e}", exc_info=True)
        return {"error": f"Unexpected error during LLM call: {e}"}


def generate_analysis_code(query: str, structured_reference_response: dict, chat_history: list):
    """
    Uses an LLM to generate Python code for data analysis.

    Args:
        query: User's question.
        structured_reference_response: Output from get_structured_reference().
        chat_history: List of (query, response) tuples.

    Returns:
        Dictionary with key "generated_code" or "error".
    """
    llm_logger.info(f"Generating analysis code for query: {query}")
    if llm is None:
        return {"error": "LLM service not available. Please check API key configuration."}

    reference_data_list = structured_reference_response.get("structured_reference", [])
    if not reference_data_list:
        return {"error": "Structured reference data is missing."}

    formatted_reference = json.dumps(reference_data_list, indent=2)

    history_context = ""
    if chat_history:
        recent = list(chat_history)[-5:]
        history_context = "\n".join([f"User: {q}\nAI Response: {a}" for q, a in recent])

    prompt_content = f"""
You are an AI data analyst and Python pandas expert.
You are working with a DataFrame named `df` and a list named `structured_reference`.

Your task is to generate executable pandas code to answer the user's query:
{query}

Here is the dataset structure:
{formatted_reference}

{history_context}

Rules:
- Only return valid Python code (no markdown).
- Do NOT include explanations or comments.
- Always print or return the result as the last line.
- Do NOT generate visualization plotting code.

Examples:
User: "Average price?"
Code: print(df['Price'].mean())

User: "Counts by category"
Code: print(df['Category'].value_counts().to_json())

Begin code generation now:
"""

    messages = [
        SystemMessage(content="Generate runnable pandas code using `df` and `structured_reference`. Output ONLY code."),
        HumanMessage(content=prompt_content),
    ]

    try:
        response = llm.invoke(messages)
        generated_code = response.content.strip()

        # Strip markdown if present
        if "```python" in generated_code:
            start = generated_code.find("```python") + len("```python")
            end = generated_code.rfind("```")
            generated_code = generated_code[start:end].strip()
        elif "```" in generated_code:
            start = generated_code.find("```") + len("```")
            end = generated_code.rfind("```")
            generated_code = generated_code[start:end].strip()

        if not generated_code:
            return {"error": "LLM returned empty code block."}

        return {"generated_code": generated_code}

    except LangChainException as e:
        llm_logger.error(f"LangChain error during code generation: {e}", exc_info=True)
        return {"error": f"LLM interaction failed: {e}"}
    except Exception as e:
        llm_logger.error(f"Unexpected error during code generation: {e}", exc_info=True)
        return {"error": f"Unexpected error: {e}"}
