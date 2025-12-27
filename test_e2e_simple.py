"""
Simplified end-to-end test that skips document processing and tests extraction directly.
This avoids rate limit issues during document processing.
"""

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
        return False
    except Exception as e:
        print(f"[FAIL] Error checking health: {e}")
        return False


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
        
        return chunks[:10]  # Limit to first 10 chunks for faster testing
    except ImportError:
        print("  Warning: pdfplumber not available")
        return None
    except Exception as e:
        print(f"  Warning: PDF parsing failed: {e}")
        return None


def extract_with_agent(session):
    """Extract rules using the agent endpoint with parsed PDF chunks."""
    print("\n" + "=" * 60)
    print("Step 2: Extracting rules with agent (direct extraction)...")
    print("=" * 60)
    
    # Parse PDF to create chunks
    print("  Parsing PDF to create chunks...")
    chunks = parse_pdf_for_chunks(PDF_PATH)
    
    if not chunks:
        print("[FAIL] Could not parse PDF")
        return None
    
    print(f"  Created {len(chunks)} chunks from PDF")
    
    payload = {
        "document_id": "test-document-id",
        "chunks": chunks,
        "confidence_threshold": 0.5,
    }
    
    print(f"  Sending extraction request...")
    print(f"  Chunks: {len(chunks)}")
    print(f"  Confidence threshold: {payload['confidence_threshold']}")
    
    try:
        # This might take a while, so set a long timeout
        response = session.post(
            f"{BASE_URL}/extraction/agent",
            json=payload,
            timeout=2000,  # ~33 minutes timeout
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
                for i, rule in enumerate(rules[:5], 1):
                    print(f"    {i}. {rule.get('name', 'Unnamed')}")
                    if rule.get('description'):
                        desc = rule['description'][:80]
                        print(f"       {desc}...")
            
            return data
        else:
            print(f"[FAIL] Extraction failed with status {response.status_code}")
            print(f"  Response: {response.text[:500]}")
            return None
            
    except requests.exceptions.Timeout:
        print(f"[FAIL] Extraction timed out")
        return None
    except Exception as e:
        print(f"[FAIL] Error during extraction: {e}")
        import traceback
        traceback.print_exc()
        return None


def main():
    """Run the simplified end-to-end test."""
    print("\n" + "=" * 60)
    print("SIMPLIFIED END-TO-END API TEST")
    print("=" * 60)
    print(f"API Base URL: {BASE_URL}")
    print(f"Test Document: {PDF_PATH}")
    print("Note: This test skips document processing to avoid rate limits")
    print()
    
    session = create_session()
    
    # Step 1: Check health
    if not check_health():
        print("\n[FAIL] Health check failed. Cannot proceed.")
        sys.exit(1)
    
    # Step 2: Extract with agent (direct, no document processing)
    result = extract_with_agent(session)
    
    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    
    if result:
        print("[OK] End-to-end test PASSED")
        print(f"  Rules extracted: {result.get('rules_count', 0)}")
        print(f"  Processing time: {result.get('processing_time_ms', 0) / 1000:.2f} seconds")
    else:
        print("[FAIL] End-to-end test FAILED")
        sys.exit(1)


if __name__ == "__main__":
    main()

