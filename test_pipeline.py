"""Test script to check document processing pipeline with sample PDF."""

import requests
import time
import json
from pathlib import Path

BASE_URL = "http://localhost:8000/api/v1"
PDF_FILE = Path("sample/MOCK Auto GenX Policy.pdf")


def upload_document():
    """Upload a document and return the document ID."""
    print(f"\n{'='*60}")
    print("STEP 1: Uploading Document")
    print(f"{'='*60}")
    print(f"Uploading document: {PDF_FILE}")
    
    if not PDF_FILE.exists():
        print(f"❌ Error: File not found: {PDF_FILE}")
        return None
    
    url = f"{BASE_URL}/documents"
    with open(PDF_FILE, "rb") as f:
        files = {"file": (PDF_FILE.name, f, "application/pdf")}
        data = {"format": "pdf", "auto_process": "true"}
        response = requests.post(url, files=files, data=data)
        response.raise_for_status()
        result = response.json()
        document_id = result.get("id") or result.get("document_id")
        print(f"✅ Document uploaded successfully. ID: {document_id}")
        print(f"   Message: {result.get('message', 'N/A')}")
        return document_id


def check_status(document_id: str, max_wait: int = 600):
    """Check document processing status with detailed logging."""
    print(f"\n{'='*60}")
    print("STEP 2: Monitoring Processing Status")
    print(f"{'='*60}")
    
    url = f"{BASE_URL}/documents/{document_id}/status"
    start_time = time.time()
    last_status = None
    last_progress = -1
    
    while time.time() - start_time < max_wait:
        try:
            response = requests.get(url)
            response.raise_for_status()
            status = response.json()
            
            # Only print if status changed
            current_status = status.get("document_status")
            current_progress = status.get("progress", 0)
            
            if current_status != last_status or abs(current_progress - last_progress) > 0.05:
                print(f"\n⏱️  [{int(time.time() - start_time)}s] Status Update:")
                print(f"   Document Status: {current_status}")
                
                if "job_status" in status:
                    job_status = status["job_status"]
                    progress_pct = current_progress * 100
                    step = status.get("current_step", "N/A")
                    print(f"   Job Status: {job_status}")
                    print(f"   Progress: {progress_pct:.1f}%")
                    print(f"   Current Step: {step}")
                
                if status.get("error"):
                    print(f"   ❌ Error: {status['error']}")
                
                last_status = current_status
                last_progress = current_progress
            
            # Check completion
            if status.get("is_ready"):
                print(f"\n✅ Processing Complete!")
                print(f"   Rules Extracted: {status.get('rules_count', 0)}")
                print(f"   Document Status: {status['document_status']}")
                return status
            
            # Check failure
            if status.get("document_status") == "failed":
                print(f"\n❌ Processing Failed!")
                if status.get("error"):
                    print(f"   Error: {status['error']}")
                return status
            
            time.sleep(5)
            
        except requests.exceptions.RequestException as e:
            print(f"⚠️  Error checking status: {e}")
            time.sleep(5)
    
    print(f"\n⏱️  Timeout after {max_wait}s")
    return status


def check_rules(document_id: str):
    """Check extracted rules."""
    print(f"\n{'='*60}")
    print("STEP 3: Checking Extracted Rules")
    print(f"{'='*60}")
    
    url = f"{BASE_URL}/extraction/rules"
    params = {"document_id": document_id}
    
    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        result = response.json()
        
        rules = result.get("rules", [])
        print(f"✅ Found {len(rules)} extracted rules")
        
        if rules:
            print("\n📋 Sample Rules (first 3):")
            for i, rule in enumerate(rules[:3], 1):
                print(f"\n   Rule {i}:")
                print(f"      ID: {rule.get('id', 'N/A')}")
                print(f"      Title: {rule.get('title', 'N/A')}")
                print(f"      Type: {rule.get('rule_type', 'N/A')}")
                if rule.get("description"):
                    desc = rule["description"][:100]
                    print(f"      Description: {desc}...")
        
        return rules
    except Exception as e:
        print(f"❌ Error fetching rules: {e}")
        return []


def check_chunks(document_id: str):
    """Check document chunks."""
    print(f"\n{'='*60}")
    print("STEP 4: Checking Document Chunks")
    print(f"{'='*60}")
    
    url = f"{BASE_URL}/documents/{document_id}/chunks"
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        result = response.json()
        
        chunks = result.get("chunks", [])
        print(f"✅ Found {len(chunks)} document chunks")
        
        if chunks:
            print("\n📄 Sample Chunks (first 3):")
            for i, chunk in enumerate(chunks[:3], 1):
                print(f"\n   Chunk {i}:")
                print(f"      ID: {chunk.get('id', 'N/A')}")
                print(f"      Page: {chunk.get('page_number', 'N/A')}")
                print(f"      Size: {len(chunk.get('content', ''))} chars")
                content_preview = chunk.get("content", "")[:100]
                print(f"      Preview: {content_preview}...")
        
        return chunks
    except Exception as e:
        print(f"❌ Error fetching chunks: {e}")
        return []


def main():
    """Main test function."""
    print("\n" + "="*60)
    print("DOCUMENT PROCESSING PIPELINE TEST")
    print("="*60)
    
    # Step 1: Upload
    document_id = upload_document()
    if not document_id:
        return
    
    # Step 2: Monitor status
    final_status = check_status(document_id)
    
    # Step 3: Check chunks
    chunks = check_chunks(document_id)
    
    # Step 4: Check rules
    rules = check_rules(document_id)
    
    # Summary
    print(f"\n{'='*60}")
    print("TEST SUMMARY")
    print(f"{'='*60}")
    print(f"Document ID: {document_id}")
    print(f"Document Status: {final_status.get('document_status', 'N/A')}")
    print(f"Chunks Created: {len(chunks)}")
    print(f"Rules Extracted: {len(rules)}")
    print(f"Processing Ready: {final_status.get('is_ready', False)}")
    
    if final_status.get("error"):
        print(f"\n❌ ERROR: {final_status['error']}")
    
    print("\n" + "="*60)


if __name__ == "__main__":
    main()



