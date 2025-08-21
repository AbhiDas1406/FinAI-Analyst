# backend/main.py
import uuid
from fastapi import FastAPI, UploadFile, File, HTTPException
from pydantic import BaseModel
import pandas as pd
import os
import logging
from dotenv import load_dotenv

# Load environment variables from .env file in the parent directory
dotenv_path = os.path.join(os.path.dirname(__file__), '..', '.env')
load_dotenv(dotenv_path=dotenv_path)

from data_processor import get_data_summary
# Import new modules for Phase 2
from llm_service import get_structured_reference, generate_analysis_code
from code_executor import safe_execute_code
from collections import deque # For in-memory chat history

# Configure logging for the main application
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
main_logger = logging.getLogger("main")


app = FastAPI()

# In-memory storage for session data
# Structure: {session_id: {"df": df, "summary": summary, "structured_reference": structured_reference, "chat_history": deque}}
sessions = {}

class AnalysisRequest(BaseModel):
    session_id: str
    query: str

@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    """
    Handles file upload, creates a new session, reads the data into a DataFrame,
    generates a data summary and structured reference, and stores the data and info in the session.
    """
    session_id = str(uuid.uuid4())
    # Use a more robust temporary file naming scheme to avoid potential conflicts
    file_location = f"/tmp/{session_id}_{file.filename.replace(' ', '_').replace('/', '_')}"
    df = None

    main_logger.info(f"Received file upload request. Generated session ID: {session_id}")

    # Ensure the /tmp directory exists
    os.makedirs(os.path.dirname(file_location), exist_ok=True)

    try:
        main_logger.info(f"Saving uploaded file to {file_location}")
        # Save the uploaded file temporarily
        with open(file_location, "wb+") as file_object:
            # Use file.read() directly in async context
            content = await file.read()
            file_object.write(content)

        main_logger.info("File saved successfully. Reading into DataFrame.")
        # Read the file into a Pandas DataFrame
        file_extension = os.path.splitext(file.filename)[1].lower()
        if file_extension == '.csv':
            df = pd.read_csv(file_location)
        elif file_extension in ['.xls', '.xlsx']:
            df = pd.read_excel(file_location)
        else:
            main_logger.warning(f"Unsupported file type uploaded: {file.filename}")
            # Clean up the temporary file before raising the error
            os.remove(file_location)
            raise HTTPException(status_code=400, detail="Unsupported file type. Please upload a CSV or Excel file.")

        main_logger.info("DataFrame created successfully.")

        # Get data summary
        main_logger.info("Generating data summary.")
        data_summary = get_data_summary(df)

        # Check if data summary generation had an error
        if "error" in data_summary:
            main_logger.error(f"Error generating data summary for session {session_id}: {data_summary['error']}")
            # Clean up the temporary file
            os.remove(file_location)
            raise HTTPException(status_code=500, detail=f"Failed to process data summary: {data_summary['error']}")

        # Get structured reference using LLM
        main_logger.info("Generating structured reference using LLM.")
        structured_reference_response = get_structured_reference(data_summary)

        # Check if structured reference generation had an error
        if "error" in structured_reference_response:
             main_logger.error(f"Error generating structured reference for session {session_id}: {structured_reference_response['error']}")
             # Clean up the temporary file
             os.remove(file_location)
             raise HTTPException(status_code=500, detail=f"Failed to generate structured reference: {structured_reference_response['error']}")

        # Initialize chat history for the new session
        chat_history = deque(maxlen=5)

        # Store the DataFrame, summary, structured reference, and chat history
        sessions[session_id] = {
            "df": df,
            "summary": data_summary,
            "structured_reference": structured_reference_response, # Store the dictionary from llm_service
            "chat_history": chat_history
        }
        main_logger.info(f"Session {session_id} created and data processed successfully.")

        # Return session ID, message, summary, and structured reference
        return {
            "session_id": session_id,
            "message": "File uploaded and session created.",
            "summary": data_summary,
            "structured_reference": structured_reference_response # Include structured reference in the response
        }

    except FileNotFoundError:
        main_logger.error(f"File not found during upload processing for session {session_id}.")
        raise HTTPException(status_code=500, detail="Internal server error: Temporary file not found.")
    except pd.errors.EmptyDataError:
        main_logger.warning(f"Uploaded file is empty for session {session_id}.")
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    except pd.errors.ParserError:
         main_logger.error(f"Error parsing file for session {session_id}.")
         raise HTTPException(status_code=400, detail="Error parsing the file. Please check its format.")
    except Exception as e:
        main_logger.error(f"An unexpected error occurred during file upload for session {session_id}: {e}", exc_info=True) # Log exception details
        raise HTTPException(status_code=500, detail=f"An unexpected error occurred during file processing: {e}")
    finally:
        # Ensure temporary file is removed in all cases if it was created
        if os.path.exists(file_location):
            main_logger.info(f"Removing temporary file: {file_location}")
            os.remove(file_location)


@app.post("/analyze")
async def analyze_data(request: AnalysisRequest):
    """
    Handles analysis requests for a given session.
    Generates and executes code, and updates chat history.
    """
    session_id = request.session_id
    query = request.query

    main_logger.info(f"Received analysis request for session {session_id} with query: '{query}'")

    if session_id not in sessions or "df" not in sessions[session_id]:
        main_logger.warning(f"Session {session_id} not found or data not available for analysis.")
        raise HTTPException(status_code=404, detail="Session not found or data not available.")

    session_data = sessions[session_id]
    df = session_data["df"]
    structured_reference = session_data["structured_reference"]
    chat_history = session_data["chat_history"]

    # Generate analysis code using LLM
    main_logger.info(f"Generating analysis code for session {session_id}.")
    # Pass the actual structured reference data structure to the LLM service
    code_generation_response = generate_analysis_code(query, structured_reference, list(chat_history))
    generated_code = code_generation_response.get("generated_code")
    code_generation_error = code_generation_response.get("error")

    if code_generation_error:
        main_logger.error(f"LLM failed to generate code for session {session_id}: {code_generation_error}")
        # If LLM failed to generate code, return the error
        response = {"query": query, "result": None, "error": f"Error generating analysis code: {code_generation_error}"}
    elif not generated_code:
        main_logger.warning(f"LLM generated no code for session {session_id}.")
         # If LLM generated no code
        response = {"query": query, "result": None, "error": "The AI could not generate code for this request."}
    else:
        # Execute the generated code
        main_logger.info(f"Executing generated code for session {session_id}.")
        # Pass the actual DataFrame and structured_reference to the executor
        execution_result = safe_execute_code(generated_code, df, structured_reference.get("structured_reference", [])) # Pass the list of dicts
        analysis_result = execution_result.get("result")
        execution_error = execution_result.get("error")

        if execution_error:
            main_logger.error(f"Code execution failed for session {session_id}: {execution_error}")
            # If code execution failed, return the error
            response = {
                "query": query,
                "result": None,
                "code_executed": generated_code, # Optionally include failed code for debugging
                "error": f"Code execution failed: {execution_error}"
            }
        else:
            main_logger.info(f"Code executed successfully for session {session_id}. Result: {analysis_result}")
            # If execution was successful, format the response
            # For now, just return the raw result.
            # In later phases, another LLM call or formatting logic will be added here.
            response = {
                "query": query,
                "result": analysis_result,
                "code_executed": generated_code,
                "error": None # Indicate no error
            }
            # Update chat history with user query and AI response (raw result for now)
            # Add the user query and the raw analysis result to the chat history
            chat_history.append((query, analysis_result))
            main_logger.info(f"Chat history updated for session {session_id}.")


    return response
