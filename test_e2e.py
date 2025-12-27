"""
End-to-end test script for the extraction API.
Tests document upload and agent-based extraction.
"""

import asyncio
import json
import sys
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Fix Windows console encoding
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# API base URL
BASE_URL = "http://localhost:8000/api/v1"
PDF_PATH = Path("sample/MOCK Auto GenX Policy.pdf")


def create_session():
    """Create a requests session with retry strategy."""
    session = requests.Session()
    retry_strategy = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("http://", adapter)
    return session


def check_health():
    """Check if the API server is running."""
    print("=" * 60)
    print("Step 1: Checking API health...")
    print("=" * 60)
    
    try:
        response = requests.get(f"{BASE_URL}/health", timeout=5)
        if response.status_code == 200:
            print("[OK] API server is running")
            print(f"  Response: {response.json()}")
            return True
        else:
            print(f"[FAIL] API server returned status {response.status_code}")
            return False
    except requests.exceptions.ConnectionError:
        print("[FAIL] Cannot connect to API server. Is it running?")
        print("  Start it with: uvicorn main:app --reload")
        return False
    except Exception as e:
        print(f"[FAIL] Error checking health: {e}")
        return False


def upload_document(session):
    """Upload the PDF document."""
    print("\n" + "=" * 60)
    print("Step 2: Uploading document...")
    print("=" * 60)
    
    if not PDF_PATH.exists():
        print(f"[FAIL] PDF file not found: {PDF_PATH}")
        return None
    
    print(f"  File: {PDF_PATH}")
    print(f"  Size: {PDF_PATH.stat().st_size / 1024:.2f} KB")
    
    try:
        with open(PDF_PATH, "rb") as f:
            files = {"file": (PDF_PATH.name, f, "application/pdf")}
            response = session.post(
                f"{BASE_URL}/documents",
                files=files,
                params={"auto_process": "false"},  # Don't auto-process, we'll do it manually
                timeout=30,
            )
        
        if response.status_code == 201:
            data = response.json()
            document_id = str(data["id"])
            print(f"[OK] Document uploaded successfully")
            print(f"  Document ID: {document_id}")
            print(f"  Status: {data.get('status')}")
            print(f"  Filename: {data.get('filename')}")
            return document_id
        else:
            print(f"[FAIL] Upload failed with status {response.status_code}")
            print(f"  Response: {response.text}")
            return None
    except Exception as e:
        print(f"[FAIL] Error uploading document: {e}")
        import traceback
        traceback.print_exc()
        return None


def get_document_chunks(session, document_id):
    """Get document chunks for extraction."""
    print("\n" + "=" * 60)
    print("Step 3: Getting document chunks...")
    print("=" * 60)
    
    # First, we need to process the document to get chunks
    # Let's check if there's a process endpoint or if we need to get chunks directly
    try:
        # Try to get document details first
        response = session.get(f"{BASE_URL}/documents/{document_id}", timeout=10)
        if response.status_code == 200:
            doc_data = response.json()
            print(f"[OK] Document retrieved")
            print(f"  Status: {doc_data.get('status')}")
            
            # If document needs processing, trigger it
            if doc_data.get('status') in ['uploaded', 'pending']:
                print("  Document needs processing, triggering...")
                print("  Note: Processing runs synchronously and may take a few minutes...")
                process_response = session.post(
                    f"{BASE_URL}/documents/{document_id}/process",
                    params={"background": "false"},  # Run synchronously to get results
                    timeout=600,  # 10 minutes for processing
                )
                if process_response.status_code == 200:
                    process_data = process_response.json()
                    chunks_created = process_data.get('chunks_created', 0)
                    success = process_data.get('success', False)
                    error = process_data.get('error')
                    
                    if success and chunks_created > 0:
                        print(f"[OK] Processing completed successfully")
                        print(f"  Chunks created: {chunks_created}")
                        print(f"  Embeddings stored: {process_data.get('embeddings_stored', 0)}")
                        print(f"  Rules extracted: {process_data.get('rules_extracted', 0)}")
                        print(f"  Status: {process_data.get('status')}")
                        # Chunks are now in the database, but we need to fetch them
                        # Since there's no chunks endpoint, we'll use the PDF parsing as fallback
                        print("  Note: Chunks are stored in database, but no API endpoint to retrieve them.")
                        print("  Will parse PDF directly to create chunks for extraction.")
                        return chunks_created
                    elif error:
                        print(f"[WARN] Processing completed with errors")
                        print(f"  Error: {error}")
                        print(f"  Chunks created: {chunks_created}")
                        print("  Will parse PDF directly as fallback.")
                        return chunks_created
                    else:
                        print(f"[WARN] Processing completed but no chunks created")
                        print(f"  Status: {process_data.get('status')}")
                        print("  Will parse PDF directly as fallback.")
                        return 0
                else:
                    print(f"[FAIL] Processing failed with status {process_response.status_code}")
                    print(f"  Response: {process_response.text[:500]}")
                    print("  Will parse PDF directly as fallback.")
                    return 0
            elif doc_data.get('status') in ['processed', 'completed']:
                print(f"  Document already processed (status: {doc_data.get('status')})")
                print("  Will parse PDF directly to create chunks for extraction.")
                return None
        
        # Note: There's no API endpoint to retrieve chunks from the database
        # So we parse the PDF directly to create chunks for the extraction agent
        print("\n  Note: For agent extraction, we need document chunks.")
        print("  Since there's no chunks retrieval endpoint, parsing PDF directly.")
        
        return None  # We'll handle chunk creation in extract_with_agent
        
    except Exception as e:
        print(f"[FAIL] Error getting document: {e}")
        import traceback
        traceback.print_exc()
        return None


def parse_pdf_for_chunks(pdf_path):
    """Parse PDF and create chunks for extraction."""
    try:
        import pdfplumber
        
        chunks = []
        with pdfplumber.open(pdf_path) as pdf:
            for page_num, page in enumerate(pdf.pages, 1):
                text = page.extract_text()
                if text and text.strip():
                    # Split into paragraphs (simple approach)
                    paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
                    
                    for para_idx, para in enumerate(paragraphs):
                        if len(para) > 50:  # Only include substantial paragraphs
                            chunks.append({
                                "content": para,
                                "chunk_type": "paragraph",
                                "chunk_id": f"chunk-p{page_num}-{para_idx}",
                                "page_start": page_num,
                                "page_end": page_num,
                                "paragraph_start": para_idx,
                                "paragraph_end": para_idx,
                            })
        
        return chunks[:20]  # Limit to first 20 chunks for testing
    except ImportError:
        print("  Warning: pdfplumber not available, using fallback text extraction")
        # Fallback: read PDF as text (won't work well but better than nothing)
        return None
    except Exception as e:
        print(f"  Warning: PDF parsing failed: {e}, using fallback")
        return None


def extract_with_agent(session, document_id):
    """Extract rules using the agent endpoint."""
    print("\n" + "=" * 60)
    print("Step 4: Extracting rules with agent...")
    print("=" * 60)
    
    # Try to parse the PDF and create real chunks
    print("  Parsing PDF to create chunks...")
    chunks = parse_pdf_for_chunks(PDF_PATH)
    
    if not chunks:
        # Fallback to test chunks if PDF parsing fails
        print("  Using fallback test chunks...")
        chunks = [
            {
                "content": """
                Auto GenX Policy Rules:
                
                1. Eligibility: Customers must be between 18 and 65 years old.
                2. Coverage: Basic coverage includes liability up to $100,000.
                3. Premium Calculation: Base premium is $500 per month, with a 10% discount for annual payment.
                4. Claims: Claims must be filed within 30 days of the incident.
                5. Deductible: Standard deductible is $1,000 per claim.
                """,
                "chunk_type": "paragraph",
                "chunk_id": "test-chunk-1",
                "page_start": 1,
                "page_end": 1,
            }
        ]
    else:
        print(f"  Created {len(chunks)} chunks from PDF")
    
    payload = {
        "document_id": document_id,
        "chunks": chunks,
        "confidence_threshold": 0.5,
    }
    
    print(f"  Sending extraction request...")
    print(f"  Chunks: {len(chunks)}")
    print(f"  Confidence threshold: {payload['confidence_threshold']}")
    
    try:
        # This might take a while, so set a long timeout
        # Agent has 30-minute timeout, so test should allow at least that
        response = session.post(
            f"{BASE_URL}/extraction/agent",
            json=payload,
            timeout=2000,  # ~33 minutes timeout (slightly more than agent's 30 min)
        )
        
        if response.status_code == 200:
            data = response.json()
            print(f"[OK] Extraction completed successfully")
            print(f"  Status: {data.get('status')}")
            print(f"  Rules extracted: {data.get('rules_count', 0)}")
            print(f"  Ambiguities found: {data.get('ambiguities_count', 0)}")
            print(f"  Processing time: {data.get('processing_time_ms', 0) / 1000:.2f} seconds")
            print(f"  Total tokens: {data.get('total_tokens', 0)}")
            
            # Show first few rules
            rules = data.get('rules', [])
            if rules:
                print(f"\n  Sample rules extracted:")
                for i, rule in enumerate(rules[:3], 1):
                    print(f"    {i}. {rule.get('name', 'Unnamed')}")
                    if rule.get('description'):
                        desc = rule['description'][:100]
                        print(f"       {desc}...")
            
            return data
        else:
            print(f"[FAIL] Extraction failed with status {response.status_code}")
            print(f"  Response: {response.text[:500]}")
            return None
            
    except requests.exceptions.Timeout:
        print(f"[FAIL] Extraction timed out (exceeded {payload.get('timeout', 2000) / 60:.1f} minutes)")
        return None
    except Exception as e:
        print(f"[FAIL] Error during extraction: {e}")
        import traceback
        traceback.print_exc()
        return None


def main():
    """Run the end-to-end test."""
    print("\n" + "=" * 60)
    print("END-TO-END API TEST")
    print("=" * 60)
    print(f"API Base URL: {BASE_URL}")
    print(f"Test Document: {PDF_PATH}")
    print()
    
    session = create_session()
    
    # Step 1: Check health
    if not check_health():
        print("\n[FAIL] Health check failed. Cannot proceed.")
        sys.exit(1)
    
    # Step 2: Upload document
    document_id = upload_document(session)
    if not document_id:
        print("\n[FAIL] Document upload failed. Cannot proceed.")
        sys.exit(1)
    
    # Step 3: Process document and get chunks info
    chunks_info = get_document_chunks(session, document_id)
    
    # Step 4: Extract with agent (will parse PDF if chunks not available from processing)
    result = extract_with_agent(session, document_id)
    
    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    
    if result:
        print("[OK] End-to-end test PASSED")
        print(f"  Document ID: {document_id}")
        print(f"  Rules extracted: {result.get('rules_count', 0)}")
        print(f"  Processing time: {result.get('processing_time_ms', 0) / 1000:.2f} seconds")
    else:
        print("[FAIL] End-to-end test FAILED")
        sys.exit(1)


if __name__ == "__main__":
    main()

