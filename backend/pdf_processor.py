"""
PDF Processing Module
Handles PDF text extraction, chunking, and content processing
"""

import io
import base64
from typing import List, Dict, Tuple
from PyPDF2 import PdfReader


class PDFProcessor:
    """Handles PDF text extraction and intelligent chunking"""
    
    def __init__(self, max_chunk_size: int = 8000):
        """
        Args:
            max_chunk_size: Maximum characters per chunk (considering model context limits)
        """
        self.max_chunk_size = max_chunk_size
        self.max_chunks = 5  # As per requirements
    
    def extract_text_from_base64(self, base64_pdf: str) -> str:
        """Extract text from base64-encoded PDF"""
        try:
            # Decode base64
            pdf_bytes = base64.b64decode(base64_pdf)
            pdf_file = io.BytesIO(pdf_bytes)
            
            # Extract text
            reader = PdfReader(pdf_file)
            text = ""
            
            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n\n"
            
            return text.strip()
        except Exception as e:
            raise Exception(f"PDF extraction failed: {str(e)}")
    
    def extract_structure(self, text: str) -> Dict:
        """
        Extract structured content from text
        Identifies: headings, subheadings, paragraphs, formulas (as text)
        """
        lines = text.split("\n")
        structure = {
            "headings": [],
            "subheadings": [],
            "paragraphs": [],
            "formulas": []
        }
        
        current_paragraph = []
        
        for line in lines:
            line = line.strip()
            if not line:
                # Save current paragraph
                if current_paragraph:
                    structure["paragraphs"].append(" ".join(current_paragraph))
                    current_paragraph = []
                continue
            
            # Heuristics for structure detection
            # Heading: ALL CAPS or starts with Chapter/Section
            if (line.isupper() and len(line) < 100) or \
               any(line.startswith(prefix) for prefix in ["Chapter", "CHAPTER", "Section", "SECTION"]):
                structure["headings"].append(line)
                if current_paragraph:
                    structure["paragraphs"].append(" ".join(current_paragraph))
                    current_paragraph = []
            
            # Subheading: Title Case and short
            elif len(line) < 80 and line[0].isupper() and not line.endswith('.'):
                words = line.split()
                if len(words) <= 10 and sum(1 for w in words if w[0].isupper()) >= len(words) * 0.5:
                    structure["subheadings"].append(line)
                    if current_paragraph:
                        structure["paragraphs"].append(" ".join(current_paragraph))
                        current_paragraph = []
                else:
                    current_paragraph.append(line)
            
            # Formula detection: contains mathematical symbols
            elif any(symbol in line for symbol in ['=', '+', '-', '×', '÷', '∫', '∑', '√', '^']):
                structure["formulas"].append(line)
                if current_paragraph:
                    structure["paragraphs"].append(" ".join(current_paragraph))
                    current_paragraph = []
            
            # Regular text
            else:
                current_paragraph.append(line)
        
        # Save last paragraph
        if current_paragraph:
            structure["paragraphs"].append(" ".join(current_paragraph))
        
        return structure
    
    def intelligent_chunk(self, text: str) -> List[Dict]:
        """
        Split text into logical chunks if it exceeds max_chunk_size
        Tries to split at natural boundaries (headings, paragraphs)
        Returns list of chunks with metadata
        """
        if len(text) <= self.max_chunk_size:
            return [{
                "chunk_id": 1,
                "text": text,
                "size": len(text),
                "start_heading": "Start"
            }]
        
        # Extract structure first
        structure = self.extract_structure(text)
        
        # Create chunks based on headings and size
        chunks = []
        current_chunk = []
        current_size = 0
        current_heading = "Introduction"
        
        # Reconstruct text with markers
        all_elements = []
        for heading in structure["headings"]:
            all_elements.append(("heading", heading))
        for subheading in structure["subheadings"]:
            all_elements.append(("subheading", subheading))
        for paragraph in structure["paragraphs"]:
            all_elements.append(("paragraph", paragraph))
        for formula in structure["formulas"]:
            all_elements.append(("formula", formula))
        
        # Sort by position in original text (approximate)
        # For simplicity, we'll process paragraphs sequentially
        for paragraph in structure["paragraphs"]:
            para_size = len(paragraph)
            
            # Check if adding this paragraph exceeds chunk size
            if current_size + para_size > self.max_chunk_size and current_chunk:
                # Save current chunk
                chunks.append({
                    "chunk_id": len(chunks) + 1,
                    "text": "\n\n".join(current_chunk),
                    "size": current_size,
                    "start_heading": current_heading
                })
                
                # Start new chunk
                current_chunk = [paragraph]
                current_size = para_size
                
                # Stop if we've reached max chunks
                if len(chunks) >= self.max_chunks:
                    break
            else:
                current_chunk.append(paragraph)
                current_size += para_size
        
        # Save last chunk
        if current_chunk and len(chunks) < self.max_chunks:
            chunks.append({
                "chunk_id": len(chunks) + 1,
                "text": "\n\n".join(current_chunk),
                "size": current_size,
                "start_heading": current_heading
            })
        
        return chunks[:self.max_chunks]  # Ensure max 5 chunks
    
    def needs_chunking(self, text: str) -> bool:
        """Check if text needs to be chunked"""
        return len(text) > self.max_chunk_size


# Global instance
pdf_processor = PDFProcessor()
