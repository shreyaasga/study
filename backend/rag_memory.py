"""
RAG-Based Student Memory System
Handles all student data storage and retrieval as local RAG memory
"""

from typing import List, Dict, Optional, Any
from datetime import datetime
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np
import json


class RAGMemorySystem:
    """
    RAG Memory for student data
    Stores all interactions, study history, weak concepts, and profile
    Uses embeddings for semantic search
    """
    
    def __init__(self):
        # Initialize embedding model (lightweight for mobile compatibility later)
        # Using all-MiniLM-L6-v2: fast, efficient, good quality
        self.embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
        self.memory_store = []  # Will be replaced with MongoDB queries
    
    def generate_embedding(self, text: str) -> List[float]:
        """Generate embedding for text"""
        embedding = self.embedding_model.encode(text)
        return embedding.tolist()
    
    def create_memory_entry(
        self,
        student_id: str,
        memory_type: str,
        content: str,
        metadata: Optional[Dict] = None
    ) -> Dict:
        """
        Create a new memory entry
        
        memory_type: 'profile', 'study_session', 'weak_concept', 'interaction', 'proof'
        """
        entry = {
            "student_id": student_id,
            "memory_type": memory_type,
            "content": content,
            "metadata": metadata or {},
            "embedding": self.generate_embedding(content),
            "timestamp": datetime.utcnow(),
            "importance": metadata.get("importance", 1) if metadata else 1
        }
        return entry
    
    def search_memories(
        self,
        student_id: str,
        query: str,
        memory_types: Optional[List[str]] = None,
        top_k: int = 5
    ) -> List[Dict]:
        """
        Search student memories using semantic similarity
        
        Args:
            student_id: Student ID
            query: Search query
            memory_types: Filter by memory types
            top_k: Number of results to return
        """
        query_embedding = self.generate_embedding(query)
        
        # This will be replaced with MongoDB vector search
        # For now, returning structure
        return []
    
    def get_student_context(self, student_id: str, max_entries: int = 20) -> str:
        """
        Retrieve comprehensive student context for AI
        Combines recent memories, weak concepts, and profile
        """
        # This will query MongoDB and construct context
        context_parts = []
        
        # Profile info
        context_parts.append("=== STUDENT PROFILE ===")
        
        # Recent study sessions
        context_parts.append("\n=== RECENT STUDY SESSIONS ===")
        
        # Weak concepts
        context_parts.append("\n=== WEAK CONCEPTS ===")
        
        # Recent interactions
        context_parts.append("\n=== RECENT INTERACTIONS ===")
        
        return "\n".join(context_parts)
    
    def update_weak_concepts(
        self,
        student_id: str,
        weak_concepts: List[str],
        reasoning: str
    ):
        """Update student's weak concepts based on AI analysis"""
        for concept in weak_concepts:
            entry = self.create_memory_entry(
                student_id=student_id,
                memory_type="weak_concept",
                content=f"Weak in: {concept}. Reason: {reasoning}",
                metadata={
                    "concept": concept,
                    "identified_at": datetime.utcnow().isoformat(),
                    "importance": 2  # Higher importance
                }
            )
            # Save to MongoDB
    
    def log_interaction(
        self,
        student_id: str,
        user_message: str,
        genie_response: str,
        genie_mood: str
    ):
        """Log Genie-student interaction"""
        content = f"User: {user_message}\nGenie ({genie_mood}): {genie_response}"
        entry = self.create_memory_entry(
            student_id=student_id,
            memory_type="interaction",
            content=content,
            metadata={
                "mood": genie_mood,
                "user_message": user_message,
                "genie_response": genie_response
            }
        )
        # Save to MongoDB
    
    def log_study_session(
        self,
        student_id: str,
        chapter: str,
        duration_minutes: int,
        concepts_covered: List[str],
        proof_provided: bool
    ):
        """Log study session"""
        content = f"Studied '{chapter}' for {duration_minutes} minutes. Concepts: {', '.join(concepts_covered)}"
        entry = self.create_memory_entry(
            student_id=student_id,
            memory_type="study_session",
            content=content,
            metadata={
                "chapter": chapter,
                "duration_minutes": duration_minutes,
                "concepts_covered": concepts_covered,
                "proof_provided": proof_provided,
                "importance": 2 if proof_provided else 1
            }
        )
        # Save to MongoDB
    
    def calculate_mastery_score(self, student_id: str, concept: str) -> float:
        """
        Calculate mastery score for a concept (0-100)
        Based on study time, revisions, quiz performance
        """
        # Will query memories and calculate
        return 50.0  # Default


# Global instance
rag_memory = RAGMemorySystem()
