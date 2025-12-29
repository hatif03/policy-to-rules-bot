"""
Diagnostic script to test document processing pipeline step by step.
This script helps identify where the pipeline is failing.
"""

import requests
import time
import json
import sys
from pathlib import Path
from typing import Optional, Dict, Any

BASE_URL = "http://localhost:8000/api/v1"
PDF_FILE = Path("sample/MOCK Auto GenX Policy.pdf")


def check_api_health() -> bool:
    """Check if API is running."""
    print("\n" + "="*70)
    print("CHECKING API HEALTH")
    print("="*70)
    try:
        response = requests.get(f"{BASE_URL.replace('/api/v1', '')}/health", timeout=5)
        if response.status_code == 200:
            print("✅ API is running")
            return True
        else:
            print(f"⚠️  API returned status {response.status_code}")
            return False
    except requests.exceptions.ConnectionError:
        print("❌ Cannot connect to API. Is the server running?")
        print(f"   Expected URL: {BASE_URL}")
        return False
    except Exception as e:
        print(f"❌ Error checking API: {e}")
        return False


def test_upload() -> Optional[str]:
    """Test document upload."""
    print("\n" + "="*70)
    print("STEP 1: TESTING DOCUMENT UPLOAD")
    print("="*70)
    
    if not PDF_FILE.exists():
        print(f"❌ File not found: {PDF_FILE}")
        print(f"   Current directory: {Path.cwd()}")
        return None
    
    file_size = PDF_FILE.stat().st_size
    print(f"📄 File: {PDF_FILE}")
    print(f"📏 Size: {file_size / 1024:.2f} KB")
    
    try:
        url = f"{BASE_URL}/documents"
        with open(PDF_FILE, "rb") as f:
            files = {"file": (PDF_FILE.name, f, "application/pdf")}
            params = {"auto_process": "false"}  # Don't auto-process yet
            response = requests.post(url, files=files, params=params, timeout=60)
            
            if response.status_code == 201:
                result = response.json()
                document_id = result.get("id") or result.get("document_id")
                print(f"✅ Upload successful!")
                print(f"   Document ID: {document_id}")
                print(f"   Status: {result.get('status', 'N/A')}")
                return document_id
            else:
                print(f"❌ Upload failed with status {response.status_code}")
                print(f"   Response: {response.text[:500]}")
                return None
                
    except Exception as e:
        print(f"❌ Upload error: {e}")
        import traceback
        traceback.print_exc()
        return None


def test_parsing(document_id: str) -> Dict[str, Any]:
    """Test document parsing."""
    print("\n" + "="*70)
    print("STEP 2: TESTING DOCUMENT PARSING")
    print("="*70)
    
    result = {"success": False, "error": None, "details": {}}
    
    try:
        # Start processing (synchronous to see immediate results)
        url = f"{BASE_URL}/documents/{document_id}/process"
        print(f"   Triggering processing...")
        
        response = requests.post(url, params={"background": "false"}, timeout=300)
        
        if response.status_code == 200:
            process_result = response.json()
            print(f"✅ Processing initiated")
            print(f"   Status: {process_result.get('status', 'N/A')}")
            print(f"   Message: {process_result.get('message', 'N/A')}")
            
            # Wait a bit and check document status
            print(f"\n   Waiting 5 seconds for parsing to complete...")
            time.sleep(5)
            
            # Check document details
            doc_url = f"{BASE_URL}/documents/{document_id}"
            doc_response = requests.get(doc_url)
            
            if doc_response.status_code == 200:
                doc = doc_response.json()
                status = doc.get("status", "unknown")
                has_content = bool(doc.get("content") or doc.get("full_content"))
                page_count = doc.get("page_count", 0)
                error_msg = doc.get("error_message")
                
                print(f"\n   Document Status: {status}")
                print(f"   Has Content: {has_content}")
                print(f"   Page Count: {page_count}")
                
                if error_msg:
                    print(f"   ⚠️  Error Message: {error_msg}")
                
                if status == "parsed" and has_content:
                    print(f"\n✅ PARSING SUCCESSFUL!")
                    result["success"] = True
                    result["details"] = {
                        "status": status,
                        "page_count": page_count,
                        "has_content": has_content
                    }
                elif status == "failed":
                    print(f"\n❌ PARSING FAILED!")
                    result["error"] = error_msg or "Unknown parsing error"
                    result["details"] = {"status": status, "error": error_msg}
                else:
                    print(f"\n⚠️  PARSING IN PROGRESS OR INCOMPLETE")
                    result["details"] = {"status": status, "has_content": has_content}
            else:
                print(f"❌ Cannot fetch document details: {doc_response.status_code}")
                result["error"] = f"Cannot fetch document: {doc_response.status_code}"
        else:
            print(f"❌ Processing request failed: {response.status_code}")
            print(f"   Response: {response.text[:500]}")
            result["error"] = f"Processing failed: {response.status_code}"
            
    except requests.exceptions.Timeout:
        print(f"❌ Request timed out (processing may be taking too long)")
        result["error"] = "Request timeout"
    except Exception as e:
        print(f"❌ Parsing test error: {e}")
        import traceback
        traceback.print_exc()
        result["error"] = str(e)
    
    return result


def test_chunking(document_id: str) -> Dict[str, Any]:
    """Test chunk extraction."""
    print("\n" + "="*70)
    print("STEP 3: TESTING CHUNK EXTRACTION")
    print("="*70)
    
    result = {"success": False, "error": None, "chunk_count": 0}
    
    try:
        url = f"{BASE_URL}/documents/{document_id}/chunks"
        response = requests.get(url, timeout=30)
        
        if response.status_code == 200:
            data = response.json()
            chunks = data.get("chunks", [])
            chunk_count = len(chunks)
            
            print(f"📊 Chunk Statistics:")
            print(f"   Total Chunks: {chunk_count}")
            
            if chunk_count > 0:
                total_chars = sum(len(c.get("content", "")) for c in chunks)
                avg_size = total_chars / chunk_count if chunk_count > 0 else 0
                
                print(f"   Total Characters: {total_chars:,}")
                print(f"   Average Chunk Size: {avg_size:.0f} chars")
                
                # Show sample
                print(f"\n📄 Sample Chunks (first 2):")
                for i, chunk in enumerate(chunks[:2], 1):
                    content = chunk.get("content", "")
                    print(f"\n   Chunk {i}:")
                    print(f"      ID: {chunk.get('id', 'N/A')[:36]}...")
                    print(f"      Page: {chunk.get('page_number', 'N/A')}")
                    print(f"      Size: {len(content)} chars")
                    print(f"      Type: {chunk.get('chunk_type', 'N/A')}")
                    preview = content[:100].replace('\n', ' ')
                    print(f"      Preview: {preview}...")
                
                print(f"\n✅ CHUNK EXTRACTION SUCCESSFUL!")
                result["success"] = True
                result["chunk_count"] = chunk_count
            else:
                print(f"\n❌ NO CHUNKS FOUND!")
                print(f"   This indicates chunking failed or document wasn't parsed")
                result["error"] = "No chunks extracted"
        else:
            print(f"❌ Failed to fetch chunks: {response.status_code}")
            print(f"   Response: {response.text[:500]}")
            result["error"] = f"HTTP {response.status_code}"
            
    except Exception as e:
        print(f"❌ Chunk extraction test error: {e}")
        import traceback
        traceback.print_exc()
        result["error"] = str(e)
    
    return result


def test_rules(document_id: str) -> Dict[str, Any]:
    """Test rule extraction."""
    print("\n" + "="*70)
    print("STEP 4: TESTING RULE EXTRACTION")
    print("="*70)
    
    result = {"success": False, "error": None, "rule_count": 0}
    
    try:
        url = f"{BASE_URL}/extraction/rules"
        params = {"document_id": document_id}
        response = requests.get(url, params=params, timeout=30)
        
        if response.status_code == 200:
            data = response.json()
            rules = data.get("rules", [])
            rule_count = len(rules)
            
            print(f"📊 Rule Statistics:")
            print(f"   Total Rules: {rule_count}")
            
            if rule_count > 0:
                # Count by type
                rule_types = {}
                for rule in rules:
                    rule_type = rule.get("rule_type", "unknown")
                    rule_types[rule_type] = rule_types.get(rule_type, 0) + 1
                
                print(f"\n   Rules by Type:")
                for rtype, count in sorted(rule_types.items()):
                    print(f"      {rtype}: {count}")
                
                # Show samples
                print(f"\n📋 Sample Rules (first 3):")
                for i, rule in enumerate(rules[:3], 1):
                    print(f"\n   Rule {i}:")
                    print(f"      ID: {rule.get('id', 'N/A')[:36]}...")
                    print(f"      Title: {rule.get('title', 'N/A')}")
                    print(f"      Type: {rule.get('rule_type', 'N/A')}")
                    print(f"      Confidence: {rule.get('confidence', 'N/A')}")
                    desc = rule.get("description", "")
                    if desc:
                        preview = desc[:150].replace('\n', ' ')
                        print(f"      Description: {preview}...")
                
                print(f"\n✅ RULE EXTRACTION SUCCESSFUL!")
                result["success"] = True
                result["rule_count"] = rule_count
            else:
                print(f"\n❌ NO RULES FOUND!")
                print(f"   This indicates rule extraction failed")
                result["error"] = "No rules extracted"
        else:
            print(f"❌ Failed to fetch rules: {response.status_code}")
            print(f"   Response: {response.text[:500]}")
            result["error"] = f"HTTP {response.status_code}"
            
    except Exception as e:
        print(f"❌ Rule extraction test error: {e}")
        import traceback
        traceback.print_exc()
        result["error"] = str(e)
    
    return result


def check_processing_job(document_id: str) -> Dict[str, Any]:
    """Check processing job status."""
    print("\n" + "="*70)
    print("STEP 5: CHECKING PROCESSING JOB STATUS")
    print("="*70)
    
    try:
        url = f"{BASE_URL}/documents/{document_id}/status"
        response = requests.get(url, timeout=10)
        
        if response.status_code == 200:
            status = response.json()
            
            print(f"📊 Processing Status:")
            print(f"   Document Status: {status.get('document_status', 'N/A')}")
            print(f"   Job Status: {status.get('job_status', 'N/A')}")
            print(f"   Progress: {status.get('progress', 0) * 100:.1f}%")
            print(f"   Current Step: {status.get('current_step', 'N/A')}")
            print(f"   Is Ready: {status.get('is_ready', False)}")
            print(f"   Rules Count: {status.get('rules_count', 0)}")
            print(f"   Chunks Count: {status.get('chunks_count', 0)}")
            
            if status.get("error"):
                print(f"\n❌ Error: {status['error']}")
                if status.get("error_details"):
                    print(f"   Details: {json.dumps(status['error_details'], indent=2)}")
            
            return status
        else:
            print(f"⚠️  Cannot fetch status: {response.status_code}")
            return {}
            
    except Exception as e:
        print(f"⚠️  Error checking status: {e}")
        return {}


def main():
    """Main diagnostic function."""
    print("\n" + "="*70)
    print("DOCUMENT PROCESSING PIPELINE DIAGNOSTIC")
    print("="*70)
    print(f"Testing with: {PDF_FILE.name}")
    
    # Check API health
    if not check_api_health():
        print("\n❌ Cannot proceed - API is not available")
        sys.exit(1)
    
    results = {
        "upload": False,
        "parsing": False,
        "chunking": False,
        "rules": False,
    }
    
    # Step 1: Upload
    document_id = test_upload()
    if not document_id:
        print("\n❌ Cannot proceed without document ID")
        sys.exit(1)
    results["upload"] = True
    
    # Step 2: Parse
    parse_result = test_parsing(document_id)
    results["parsing"] = parse_result.get("success", False)
    
    if not results["parsing"]:
        print("\n⚠️  PARSING FAILED - Cannot proceed to chunking")
        print(f"   Error: {parse_result.get('error', 'Unknown')}")
        check_processing_job(document_id)
        sys.exit(1)
    
    # Step 3: Check chunks
    chunk_result = test_chunking(document_id)
    results["chunking"] = chunk_result.get("success", False)
    
    if not results["chunking"]:
        print("\n⚠️  CHUNKING FAILED - Cannot proceed to rule extraction")
        print(f"   Error: {chunk_result.get('error', 'Unknown')}")
    
    # Step 4: Check rules
    rule_result = test_rules(document_id)
    results["rules"] = rule_result.get("success", False)
    
    if not results["rules"]:
        print("\n⚠️  RULE EXTRACTION FAILED")
        print(f"   Error: {rule_result.get('error', 'Unknown')}")
    
    # Final status check
    check_processing_job(document_id)
    
    # Summary
    print("\n" + "="*70)
    print("DIAGNOSTIC SUMMARY")
    print("="*70)
    print(f"Document ID: {document_id}")
    print(f"\nStep Results:")
    print(f"  ✅ Upload: {'PASS' if results['upload'] else 'FAIL'}")
    print(f"  {'✅' if results['parsing'] else '❌'} Parsing: {'PASS' if results['parsing'] else 'FAIL'}")
    print(f"  {'✅' if results['chunking'] else '❌'} Chunking: {'PASS' if results['chunking'] else 'FAIL'}")
    print(f"  {'✅' if results['rules'] else '❌'} Rules: {'PASS' if results['rules'] else 'FAIL'}")
    
    # Failure analysis
    print(f"\n{'='*70}")
    if not results["parsing"]:
        print("❌ FAILURE POINT: Document Parsing")
        print("   Possible causes:")
        print("   - PDF parser failed to extract text")
        print("   - Document format not supported")
        print("   - Storage/MinIO connection issue")
        print("   - Parser configuration error")
    elif not results["chunking"]:
        print("❌ FAILURE POINT: Chunk Extraction")
        print("   Possible causes:")
        print("   - Semantic chunker failed")
        print("   - Chunking configuration issue")
        print("   - Database connection issue")
        print("   - RAG pipeline initialization failed")
    elif not results["rules"]:
        print("❌ FAILURE POINT: Rule Extraction")
        print("   Possible causes:")
        print("   - LLM provider not available (Ollama/vLLM)")
        print("   - Extraction agent timeout")
        print("   - LLM API error")
        print("   - Confidence threshold too high")
        print("   - Chunks contain no extractable rules")
    else:
        print("✅ ALL STEPS PASSED!")
    
    print("="*70 + "\n")


if __name__ == "__main__":
    main()




