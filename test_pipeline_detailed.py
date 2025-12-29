"""Detailed test script to check document processing pipeline step by step."""

import requests
import time
import json
from pathlib import Path
from typing import Optional

BASE_URL = "http://localhost:8000/api/v1"
PDF_FILE = Path("sample/MOCK Auto GenX Policy.pdf")


def test_upload() -> Optional[str]:
    """Test document upload."""
    print(f"\n{'='*70}")
    print("STEP 1: Testing Document Upload")
    print(f"{'='*70}")
    
    if not PDF_FILE.exists():
        print(f"❌ Error: File not found: {PDF_FILE}")
        return None
    
    print(f"📄 File: {PDF_FILE}")
    print(f"📏 Size: {PDF_FILE.stat().st_size / 1024:.2f} KB")
    
    try:
        url = f"{BASE_URL}/documents"
        with open(PDF_FILE, "rb") as f:
            files = {"file": (PDF_FILE.name, f, "application/pdf")}
            response = requests.post(url, files=files, params={"auto_process": "false"})
            response.raise_for_status()
            result = response.json()
            document_id = result.get("id") or result.get("document_id")
            print(f"✅ Upload successful!")
            print(f"   Document ID: {document_id}")
            print(f"   Status: {result.get('status', 'N/A')}")
            return document_id
    except requests.exceptions.RequestException as e:
        print(f"❌ Upload failed: {e}")
        if hasattr(e.response, 'text'):
            print(f"   Response: {e.response.text[:500]}")
        return None


def test_parsing(document_id: str) -> bool:
    """Test document parsing."""
    print(f"\n{'='*70}")
    print("STEP 2: Testing Document Parsing")
    print(f"{'='*70}")
    
    try:
        # Trigger parsing by starting processing
        url = f"{BASE_URL}/documents/{document_id}/process"
        response = requests.post(url, params={"background": "false"})
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Parsing initiated")
            print(f"   Status: {result.get('status', 'N/A')}")
            return True
        else:
            print(f"⚠️  Status code: {response.status_code}")
            print(f"   Response: {response.text[:500]}")
            return False
            
    except Exception as e:
        print(f"❌ Parsing test failed: {e}")
        return False


def check_parsing_status(document_id: str) -> dict:
    """Check if document was parsed successfully."""
    print(f"\n   Checking parsing status...")
    
    try:
        url = f"{BASE_URL}/documents/{document_id}"
        response = requests.get(url)
        response.raise_for_status()
        doc = response.json()
        
        status = doc.get("status", "unknown")
        has_content = bool(doc.get("content") or doc.get("full_content"))
        page_count = doc.get("page_count", 0)
        
        print(f"   Document Status: {status}")
        print(f"   Has Content: {has_content}")
        print(f"   Page Count: {page_count}")
        
        if status == "parsed" and has_content:
            print(f"✅ Parsing successful!")
            return {"success": True, "page_count": page_count}
        elif status == "failed":
            error = doc.get("error_message", "Unknown error")
            print(f"❌ Parsing failed: {error}")
            return {"success": False, "error": error}
        else:
            print(f"⚠️  Parsing in progress or incomplete")
            return {"success": False, "status": status}
            
    except Exception as e:
        print(f"❌ Error checking parsing status: {e}")
        return {"success": False, "error": str(e)}


def check_chunks(document_id: str) -> dict:
    """Test chunk extraction."""
    print(f"\n{'='*70}")
    print("STEP 3: Testing Chunk Extraction")
    print(f"{'='*70}")
    
    try:
        url = f"{BASE_URL}/documents/{document_id}/chunks"
        response = requests.get(url)
        response.raise_for_status()
        result = response.json()
        
        chunks = result.get("chunks", [])
        chunk_count = len(chunks)
        
        print(f"📊 Chunk Statistics:")
        print(f"   Total Chunks: {chunk_count}")
        
        if chunk_count > 0:
            total_chars = sum(len(c.get("content", "")) for c in chunks)
            avg_chunk_size = total_chars / chunk_count if chunk_count > 0 else 0
            
            print(f"   Total Characters: {total_chars:,}")
            print(f"   Average Chunk Size: {avg_chunk_size:.0f} chars")
            
            # Show sample chunks
            print(f"\n📄 Sample Chunks (first 3):")
            for i, chunk in enumerate(chunks[:3], 1):
                content = chunk.get("content", "")
                print(f"\n   Chunk {i}:")
                print(f"      ID: {chunk.get('id', 'N/A')}")
                print(f"      Page: {chunk.get('page_number', 'N/A')}")
                print(f"      Size: {len(content)} chars")
                print(f"      Type: {chunk.get('chunk_type', 'N/A')}")
                preview = content[:150].replace('\n', ' ')
                print(f"      Preview: {preview}...")
            
            print(f"\n✅ Chunk extraction successful!")
            return {"success": True, "chunk_count": chunk_count, "chunks": chunks}
        else:
            print(f"❌ No chunks found!")
            return {"success": False, "error": "No chunks extracted"}
            
    except Exception as e:
        print(f"❌ Chunk extraction failed: {e}")
        return {"success": False, "error": str(e)}


def check_rules(document_id: str) -> dict:
    """Test rule extraction."""
    print(f"\n{'='*70}")
    print("STEP 4: Testing Rule Extraction")
    print(f"{'='*70}")
    
    try:
        url = f"{BASE_URL}/extraction/rules"
        params = {"document_id": document_id}
        response = requests.get(url, params=params)
        response.raise_for_status()
        result = response.json()
        
        rules = result.get("rules", [])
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
            for rtype, count in rule_types.items():
                print(f"      {rtype}: {count}")
            
            # Show sample rules
            print(f"\n📋 Sample Rules (first 5):")
            for i, rule in enumerate(rules[:5], 1):
                print(f"\n   Rule {i}:")
                print(f"      ID: {rule.get('id', 'N/A')}")
                print(f"      Title: {rule.get('title', 'N/A')}")
                print(f"      Type: {rule.get('rule_type', 'N/A')}")
                print(f"      Confidence: {rule.get('confidence', 'N/A')}")
                desc = rule.get("description", "")
                if desc:
                    preview = desc[:200].replace('\n', ' ')
                    print(f"      Description: {preview}...")
            
            print(f"\n✅ Rule extraction successful!")
            return {"success": True, "rule_count": rule_count, "rules": rules}
        else:
            print(f"❌ No rules found!")
            return {"success": False, "error": "No rules extracted"}
            
    except Exception as e:
        print(f"❌ Rule extraction failed: {e}")
        if hasattr(e, 'response') and e.response:
            print(f"   Response: {e.response.text[:500]}")
        return {"success": False, "error": str(e)}


def check_processing_status(document_id: str) -> dict:
    """Check overall processing status."""
    print(f"\n{'='*70}")
    print("STEP 5: Checking Overall Processing Status")
    print(f"{'='*70}")
    
    try:
        url = f"{BASE_URL}/documents/{document_id}/status"
        response = requests.get(url)
        response.raise_for_status()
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
        
    except Exception as e:
        print(f"❌ Error checking status: {e}")
        return {"error": str(e)}


def main():
    """Main test function."""
    print("\n" + "="*70)
    print("DETAILED DOCUMENT PROCESSING PIPELINE TEST")
    print("="*70)
    
    results = {
        "upload": False,
        "parsing": False,
        "chunks": False,
        "rules": False,
    }
    
    # Step 1: Upload
    document_id = test_upload()
    if not document_id:
        print("\n❌ Cannot proceed without document ID")
        return
    results["upload"] = True
    
    # Step 2: Parse
    parse_initiated = test_parsing(document_id)
    if parse_initiated:
        print("\n   Waiting for parsing to complete...")
        time.sleep(10)  # Wait for parsing
    
    parse_status = check_parsing_status(document_id)
    results["parsing"] = parse_status.get("success", False)
    
    # Step 3: Check chunks
    chunk_result = check_chunks(document_id)
    results["chunks"] = chunk_result.get("success", False)
    
    # Step 4: Check rules
    rule_result = check_rules(document_id)
    results["rules"] = rule_result.get("success", False)
    
    # Step 5: Overall status
    overall_status = check_processing_status(document_id)
    
    # Summary
    print(f"\n{'='*70}")
    print("TEST SUMMARY")
    print(f"{'='*70}")
    print(f"Document ID: {document_id}")
    print(f"\nStep Results:")
    print(f"  ✅ Upload: {'PASS' if results['upload'] else 'FAIL'}")
    print(f"  {'✅' if results['parsing'] else '❌'} Parsing: {'PASS' if results['parsing'] else 'FAIL'}")
    print(f"  {'✅' if results['chunks'] else '❌'} Chunks: {'PASS' if results['chunks'] else 'FAIL'}")
    print(f"  {'✅' if results['rules'] else '❌'} Rules: {'PASS' if results['rules'] else 'FAIL'}")
    
    if not results["parsing"]:
        print(f"\n⚠️  PARSING FAILED - Check document status and logs")
    if not results["chunks"]:
        print(f"\n⚠️  CHUNK EXTRACTION FAILED - Check chunking logic")
    if not results["rules"]:
        print(f"\n⚠️  RULE EXTRACTION FAILED - Check extraction agent")
    
    print(f"\n{'='*70}")


if __name__ == "__main__":
    main()




