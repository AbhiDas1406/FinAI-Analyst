# backend/code_executor.py
import pandas as pd
import json
import io
import sys
import logging
from contextlib import redirect_stdout, redirect_stderr

# Configure logging for the code executor
logging.getLogger("code_executor").setLevel(logging.INFO)
executor_logger = logging.getLogger("code_executor")


def safe_execute_code(code: str, df: pd.DataFrame, structured_reference: dict):
    """
    Safely executes the given Python code in a limited environment.
    Provides access to 'df' (Pandas DataFrame) and 'structured_reference'.
    Captures stdout and stderr.

    Args:
        code: The Python code string to execute.
        df: The Pandas DataFrame to make available to the code.
        structured_reference: The structured reference dictionary to make available.

    Returns:
        A dictionary containing the execution result (stdout) or an error message (stderr + exception).
    """
    executor_logger.info(f"Attempting to execute code:\n{code}")

    # Define the allowed environment for code execution
    # This is a basic sandbox and should be enhanced for production environments
    # Allowed modules and variables
    allowed_globals = {
        'pd': pd, # Allow access to pandas functions via pd.
        'df': df, # Provide the DataFrame
        'structured_reference': structured_reference, # Provide the structured reference
        'json': json, # Allow json for data serialization
        'io': io, # Allow io for capturing output
        'sys': sys, # Allow sys for redirecting output
        'redirect_stdout': redirect_stdout,
        'redirect_stderr': redirect_stderr,
    }

    # Restrict builtins to prevent access to sensitive functions (e.g., file system access, network)
    # This is a crucial security measure. Expand this list carefully.
    # A more robust sandbox mechanism is highly recommended for production.
    allowed_builtins = {
        'print': print,
        'str': str,
        'int': int,
        'float': float,
        'bool': bool,
        'list': list,
        'dict': dict,
        'tuple': tuple,
        'set': set,
        'len': len,
        'sum': sum,
        'min': min,
        'max': max,
        'abs': abs,
        'round': round,
        'isinstance': isinstance,
        'issubclass': issubclass,
        'Exception': Exception,
        'TypeError': TypeError,
        'ValueError': ValueError,
        'KeyError': KeyError,
        'AttributeError': AttributeError,
        'IndexError': IndexError,
        'StopIteration': StopIteration,
        'enumerate': enumerate,
        'range': range,
        'zip': zip,
        'map': map,
        'filter': filter,
        'sorted': sorted,
        'all': all,
        'any': any,
        'callable': callable,
        'chr': chr,
        'ord': ord,
        'divmod': divmod,
        'hash': hash,
        'id': id,
        'input': input, # Allow input if interactive code is expected (unlikely here, but as an example)
        'iter': iter,
        'next': next,
        'pow': pow,
        'repr': repr,
        'round': round,
        'slice': slice,
        'sum': sum,
        'type': type,
    }

    stdout_buffer = io.StringIO()
    stderr_buffer = io.StringIO()

    result = None
    error = None

    try:
        # Compile the code before executing to catch syntax errors early
        # Use 'exec' mode as the code is a sequence of statements
        compiled_code = compile(code, '<string>', 'exec')
        executor_logger.info("Code compiled successfully.")

        # Execute the compiled code within the limited environment
        with redirect_stdout(stdout_buffer), redirect_stderr(stderr_buffer):
            exec(compiled_code, {"__builtins__": allowed_builtins}, allowed_globals)

        # Capture the standard output
        result = stdout_buffer.getvalue().strip()
        captured_stderr = stderr_buffer.getvalue().strip()

        if captured_stderr:
             # If there's output on stderr, it might indicate warnings or other messages
             # Decide how to handle this - here we'll include it in a success message
             executor_logger.warning(f"Code execution produced stderr output:\n{captured_stderr}")
             # Append stderr to the result for visibility
             result = f"{result}\nSTDERR:\n{captured_stderr}"


        executor_logger.info("Code executed successfully.")
        return {"result": result, "error": None}

    except Exception as e:
        # Capture any exception during execution
        captured_stderr = stderr_buffer.getvalue().strip()
        error = f"Execution Error: {type(e).__name__}: {e}"
        if captured_stderr:
             error += f"\nStderr: {captured_stderr}"
        executor_logger.error(f"Error during code execution: {error}")
        return {"result": None, "error": error}
