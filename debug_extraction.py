"""
Debug script to test rule extraction from a single chunk.
Shows LLM responses, parsing results, and helps diagnose extraction issues.
"""

import asyncio
import json
import sys
from pathlib import Path

# Fix Windows console encoding
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

from config import get_logger
from models.rule import SourceAnchorSchema
from services.document.chunker import ChunkAnchor, DocumentChunk
from services.extraction.simple_extractor import SimpleRuleExtractor
from services.llm.factory import create_llm_provider
from services.extraction.prompts import ExtractionPrompts

logger = get_logger(__name__)


def parse_pdf_for_chunks(pdf_path: Path, max_chunks: int = 3) -> list[dict]:
    """Parse PDF and create chunks for extraction."""
    try:
        import pdfplumber
        
        chunks = []
        with pdfplumber.open(pdf_path) as pdf:
            for page_num, page in enumerate(pdf.pages[:5], 1):  # First 5 pages
                text = page.extract_text()
                if text and text.strip():
                    # Split into paragraphs
                    paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
                    
                    for para_idx, para in enumerate(paragraphs):
                        if len(para) > 100:  # Only include substantial paragraphs
                            chunks.append({
                                "content": para,
                                "chunk_type": "paragraph",
                                "chunk_id": f"chunk-p{page_num}-{para_idx}",
                                "page_start": page_num,
                                "page_end": page_num,
                                "paragraph_start": para_idx,
                                "paragraph_end": para_idx,
                            })
                            if len(chunks) >= max_chunks:
                                return chunks
        
        return chunks
    except ImportError:
        print("ERROR: pdfplumber not installed. Install with: pip install pdfplumber")
        return []
    except Exception as e:
        print(f"ERROR: PDF parsing failed: {e}")
        return []


async def test_single_chunk_extraction(chunk_content: str, chunk_id: str = "test-chunk-1"):
    """Test extraction from a single chunk with detailed debugging."""
    print("=" * 80)
    print("TESTING SINGLE CHUNK EXTRACTION")
    print("=" * 80)
    
    # Create LLM provider
    print("\n[1] Creating LLM provider...")
    try:
        llm = create_llm_provider()
        print(f"  ✓ LLM Provider: {llm.provider_name if hasattr(llm, 'provider_name') else 'unknown'}")
        
        # Test LLM availability
        is_available = await llm.is_available()
        if not is_available:
            print("  ✗ LLM provider is not available!")
            return
        print("  ✓ LLM provider is available")
    except Exception as e:
        print(f"  ✗ Failed to create LLM provider: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # Create extractor
    print("\n[2] Creating rule extractor...")
    extractor = SimpleRuleExtractor(llm, max_tokens=4096, temperature=0.1)
    print("  ✓ Extractor created")
    
    # Create source anchor
    source_anchor = SourceAnchorSchema(
        document_id="test-document",
        chunk_ids=[chunk_id],
        pages=[1],
    )
    
    # Show the chunk content
    print("\n[3] Chunk content to extract from:")
    print("-" * 80)
    print(chunk_content[:500] + ("..." if len(chunk_content) > 500 else ""))
    print("-" * 80)
    print(f"  Total length: {len(chunk_content)} characters")
    
    # Show the prompt that will be sent
    print("\n[4] Extraction prompt preview:")
    print("-" * 80)
    system_prompt = ExtractionPrompts.SYSTEM_PROMPT
    user_prompt = ExtractionPrompts.format_extraction_prompt(chunk_content)
    print(f"System Prompt (first 200 chars): {system_prompt[:200]}...")
    print(f"\nUser Prompt (first 500 chars): {user_prompt[:500]}...")
    print("-" * 80)
    
    # Test LLM call directly to see raw response
    print("\n[5] Testing LLM call directly...")
    print("-" * 80)
    try:
        from services.llm.provider import LLMMessage
        
        messages = [
            LLMMessage(role="system", content=system_prompt),
            LLMMessage(role="user", content=user_prompt),
        ]
        
        print("  Calling LLM...")
        response = await llm.complete(
            messages=messages,
            temperature=0.1,
            max_tokens=4096,
        )
        
        print(f"  ✓ LLM responded")
        print(f"  Response length: {len(response.content)} characters")
        print(f"  Total tokens: {response.total_tokens}")
        
        # Show raw response
        print("\n[6] Raw LLM Response:")
        print("=" * 80)
        print(response.content)
        print("=" * 80)
        
        # Try to parse the response
        print("\n[7] Parsing LLM response...")
        print("-" * 80)
        rules = extractor._parse_extraction_response(response.content, source_anchor)
        print(f"  Parsed rules: {len(rules)}")
        
        if rules:
            print("\n[8] Extracted Rules:")
            print("=" * 80)
            for i, rule in enumerate(rules, 1):
                print(f"\nRule {i}:")
                print(f"  Name: {rule.name}")
                print(f"  Description: {rule.description}")
                print(f"  Confidence: {rule.confidence_score}")
                print(f"  Inputs: {len(rule.inputs)}")
                for inp in rule.inputs:
                    print(f"    - {inp.name} ({inp.data_type.value})")
                print(f"  Outputs: {len(rule.outputs)}")
                for out in rule.outputs:
                    print(f"    - {out.name} ({out.data_type.value})")
                print(f"  Conditions: {len(rule.conditions) if rule.conditions else 0}")
                print(f"  Calculations: {len(rule.calculations) if rule.calculations else 0}")
        else:
            print("  ✗ No rules extracted!")
            print("\n[8] Debugging why no rules were extracted...")
            print("-" * 80)
            
            # Try to parse as JSON
            try:
                cleaned = response.content.strip()
                if cleaned.startswith("```json"):
                    cleaned = cleaned[7:]
                if cleaned.startswith("```"):
                    cleaned = cleaned[3:]
                if cleaned.endswith("```"):
                    cleaned = cleaned[:-3]
                cleaned = cleaned.strip()
                
                data = json.loads(cleaned)
                print(f"  ✓ Response is valid JSON")
                print(f"  Keys in response: {list(data.keys())}")
                
                if "rules" in data:
                    rules_data = data["rules"]
                    print(f"  'rules' key found with {len(rules_data)} items")
                    if len(rules_data) == 0:
                        print("  ⚠ 'rules' array is empty - LLM didn't find any rules")
                    else:
                        print("  ⚠ 'rules' array has items but parsing failed")
                        print(f"  First rule data: {json.dumps(rules_data[0], indent=2)[:500]}")
                else:
                    print("  ✗ 'rules' key not found in response")
                    print(f"  Available keys: {list(data.keys())}")
            except json.JSONDecodeError as e:
                print(f"  ✗ Response is not valid JSON: {e}")
                print(f"  Response starts with: {response.content[:100]}")
            except Exception as e:
                print(f"  ✗ Error parsing response: {e}")
                import traceback
                traceback.print_exc()
        
    except Exception as e:
        print(f"  ✗ LLM call failed: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # Now test with the extractor method
    print("\n[9] Testing with extractor.extract_from_text()...")
    print("-" * 80)
    try:
        rules = await extractor.extract_from_text(chunk_content, source_anchor)
        print(f"  ✓ Extraction completed")
        print(f"  Rules extracted: {len(rules)}")
        
        if rules:
            print("\n  Extracted Rules Summary:")
            for i, rule in enumerate(rules, 1):
                print(f"    {i}. {rule.name} (confidence: {rule.confidence_score})")
        else:
            print("  ✗ No rules extracted")
    except Exception as e:
        print(f"  ✗ Extraction failed: {e}")
        import traceback
        traceback.print_exc()


async def main():
    """Main function to run debug tests."""
    pdf_path = Path("sample/MOCK Auto GenX Policy.pdf")
    
    if not pdf_path.exists():
        print(f"ERROR: PDF not found at {pdf_path}")
        return
    
    print("=" * 80)
    print("RULE EXTRACTION DEBUG SCRIPT")
    print("=" * 80)
    print(f"PDF: {pdf_path}")
    print()
    
    # Parse PDF to get chunks
    print("Parsing PDF to get test chunks...")
    chunks = parse_pdf_for_chunks(pdf_path, max_chunks=3)
    
    if not chunks:
        print("ERROR: Could not parse PDF or no chunks found")
        print("\nUsing fallback test chunk...")
        test_chunk = """
        Auto GenX Policy Rules:
        
        1. Eligibility: Customers must be between 18 and 65 years old to qualify for coverage.
        2. Coverage: Basic coverage includes liability up to $100,000 per incident.
        3. Premium Calculation: Base premium is $500 per month, with a 10% discount for annual payment.
        4. Claims: Claims must be filed within 30 days of the incident date.
        5. Deductible: Standard deductible is $1,000 per claim, with a maximum of $5,000 per year.
        """
        await test_single_chunk_extraction(test_chunk, "fallback-chunk")
    else:
        print(f"Found {len(chunks)} chunks from PDF")
        
        # Test with first chunk
        if chunks:
            print(f"\nTesting with chunk 1 of {len(chunks)}...")
            await test_single_chunk_extraction(
                chunks[0]["content"],
                chunks[0]["chunk_id"]
            )
        
        # Test with additional chunks if available
        if len(chunks) > 1:
            print("\n" + "=" * 80)
            print(f"Testing with chunk 2 of {len(chunks)}...")
            await test_single_chunk_extraction(
                chunks[1]["content"],
                chunks[1]["chunk_id"]
            )


if __name__ == "__main__":
    asyncio.run(main())





