# AI-Powered Unified Medical Record Management & Analysis System

Unified medical record management and analysis system designed as a local prototype to assist doctors by extracting structured data from uploaded PDFs, scans, and photos.

## Prerequisites

- **Python 3.11**
- **Tesseract OCR** installed on your system:
  - **Windows**: Download and run the installer from [UB-Mannheim/tesseract](https://github.com/UB-Mannheim/tesseract/wiki). Ensure Tesseract is added to your system `PATH`.
  - **Linux (Ubuntu/Debian)**: `sudo apt-get install tesseract-ocr`
  - **macOS**: `brew install tesseract`

## Setup Instructions

1. **Clone the repository and navigate to the project root:**
   ```bash
   cd mini
   ```

2. **Create and activate a virtual environment:**
   - On Windows:
     ```powershell
     python -m venv venv
     .\venv\Scripts\Activate.ps1
     ```
   - On Linux/macOS:
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables:**
   Copy the example environment file and update values as needed:
   - On Windows:
     ```powershell
     copy .env.example .env
     ```
   - On Linux/macOS:
     ```bash
     cp .env.example .env
     ```

## Running the Application

### 1. Run the Backend API
Start the FastAPI backend with Uvicorn:
```bash
uvicorn backend.main:app --reload --port 8000
```
API documentation will be available at `http://localhost:8000/docs`.

### 2. Run the Dashboard
Start the Streamlit dashboard in a separate terminal:
```bash
streamlit run dashboard/app.py
```
The dashboard interface will open in your browser at `http://localhost:8501`.

## Testing

Run the test suite with pytest:
```bash
pytest
```
