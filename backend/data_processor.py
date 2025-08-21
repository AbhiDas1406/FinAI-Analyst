# backend/data_processor.py
import pandas as pd
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def get_data_summary(df: pd.DataFrame):
    """
    Extracts metadata and a small sample of rows from a Pandas DataFrame.

    Args:
        df: The input Pandas DataFrame.

    Returns:
        A dictionary containing metadata and sample rows, or an error message.
    """
    logging.info("Starting data summary generation.")
    if df.empty:
        logging.warning("DataFrame is empty. Returning empty summary.")
        return {"metadata": {}, "sample_rows": []}

    try:
        metadata = {
            "columns": df.columns.tolist(),
            "dtypes": df.dtypes.astype(str).to_dict(),
            "shape": df.shape,
            "null_counts": df.isnull().sum().to_dict(),
        }
        # Get the first 5 rows as a list of dictionaries
        sample_rows = df.head().to_dict(orient='records')
        logging.info("Successfully generated data summary.")
        return {"metadata": metadata, "sample_rows": sample_rows}

    except Exception as e:
        logging.error(f"Error during data summary generation: {e}")
        # Return an error structure for clarity in the API response
        return {"error": f"Could not generate data summary: {e}"}
