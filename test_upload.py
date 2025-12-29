"""Test script for uploading and processing a document."""

import requests
import time
import json
from pathlib import Path

BASE_URL = "http://localhost:8000/api/v1"
PDF_FILE = Path("sample/MOCK Auto GenX Policy.pdf")

def upload_document():
    """Upload a document and return the document ID."""
    print(f"Uploading document: {PDF_FILE}")
    
    if not PDF_FILE.exists():
        print(f"Error: File not found: {PDF_FILE}")
        return None
    
    url = f"{BASE_URL}/documents"
    with open(PDF_FILE, "rb") as f:
        files = {"file": (PDF_FILE.name, f, "application/pdf")}
        data = {"format": "pdf"}
        response = requests.post(url, files=files, data=data)
        response.raise_for_status()
        result = response.json()
        print(f"Response: {json.dumps(result, indent=2)}")
        document_id = result.get("document_id") or result.get("id")
        print(f"Document uploaded successfully. ID: {document_id}")
        return document_id

def check_status(document_id):
    """Check document processing status."""
    url = f"{BASE_URL}/documents/{document_id}/status"
    response = requests.get(url)
    response.raise_for_status()
    return response.json()

def wait_for_processing(document_id, max_wait=300, check_interval=5):
    """Wait for document processing to complete."""
    print(f"Waiting for processing to complete (max {max_wait}s)...")
    start_time = time.time()
    
    while time.time() - start_time < max_wait:
        status = check_status(document_id)
        doc_status = status.get("document_status")
        job_status = status.get("job_status")
        progress = status.get("progress", 0)
        step = status.get("step", "")
        
        print(f"Status: {doc_status}, Job: {job_status}, Progress: {progress:.1%}, Step: {step}")
        
        if doc_status in ["extracted", "parsed", "failed"]:
            return status
        
        time.sleep(check_interval)
    
    print("Timeout waiting for processing")
    return check_status(document_id)

def get_rules(document_id):
    """Get extracted rules for a document."""
    url = f"{BASE_URL}/extraction/rules"
    params = {"document_id": document_id}
    response = requests.get(url, params=params)
    response.raise_for_status()
    return response.json()

def main():
    """Main test function."""
    try:
        # Upload document
        document_id = upload_document()
        if not document_id:
            return
        
        # Wait for processing
        status = wait_for_processing(document_id)
        print(f"\nFinal status: {json.dumps(status, indent=2)}")
        
        # Get extracted rules
        if status.get("has_rules"):
            print("\nFetching extracted rules...")
            rules = get_rules(document_id)
            print(f"Found {len(rules.get('rules', []))} rules")
            if rules.get("rules"):
                print(f"First rule: {json.dumps(rules['rules'][0], indent=2)}")
        
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()

