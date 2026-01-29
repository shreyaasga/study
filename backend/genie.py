"""
Genie Orchestrator
Central controller that decides flow, tone, and which AI to call
Inspired by Duolingo bird: funny, sarcastic, mildly strict
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import random

from ai_services import teacher_ai, planner_ai
from rag_memory import rag_memory


class GeniePersonality:
    """Genie's personality system - strict but funny mentor"""
    
    MOODS = {
        "proud": {
            "emoji": "😊",
            "expressions": [
                "Impressive. You're actually studying.",
                "Five days straight. I'm impressed. Don't ruin it.",
                "Finally, some progress. Keep it up.",
                "Not bad. For once."
            ]
        },
        "neutral": {
            "emoji": "😐",
            "expressions": [
                "Let's get to work.",
                "Another day, another chapter.",
                "Alright, what do you need?",
                "I'm watching."
            ]
        },
        "annoyed": {
            "emoji": "😒",
            "expressions": [
                "Interesting choice. Ignoring your future again?",
                "Missed study. Classic move.",
                "Your streak just died. Happy?",
                "We had plans. You didn't show up.",
                "Great. Now we're behind schedule."
            ]
        },
        "strict": {
            "emoji": "😠",
            "expressions": [
                "No excuses. Study. Now.",
                "You said you'd study 2 hours. Where are they?",
                "Trust score dropping. Keep it up.",
                "I don't believe you without proof."
            ]
        },
        "motivational": {
            "emoji": "💪",
            "expressions": [
                "You've got this. One step at a time.",
                "Tough chapter, but you can handle it.",
                "Every master was once a beginner.",
                "Progress over perfection. Let's go."
            ]
        }
    }
    
    @staticmethod
    def get_mood_expression(mood: str) -> str:
        """Get a random expression for the given mood"""
        if mood not in GeniePersonality.MOODS:
            mood = "neutral"
        return random.choice(GeniePersonality.MOODS[mood]["expressions"])
    
    @staticmethod
    def determine_mood(student_state: Dict) -> str:
        """Determine Genie's mood based on student state"""
        trust_score = student_state.get("trust_score", 50)
        streak = student_state.get("streak", 0)
        missed_goals = student_state.get("missed_goals_count", 0)
        
        # Decision logic
        if missed_goals > 2:
            return "annoyed"
        elif trust_score < 30:
            return "strict"
        elif streak >= 5:
            return "proud"
        elif trust_score > 70 and streak > 0:
            return "proud"
        elif missed_goals == 1:
            return "annoyed"
        else:
            return "neutral"


class GenieOrchestrator:
    """
    Genie - The Central Controller
    
    NOT an AI model - a controller entity that:
    - Queries RAG memory
    - Calls PlannerAI or TeacherAI
    - Decides tone and actions
    - Controls app flow
    - Validates study proofs
    """
    
    def __init__(self):
        self.personality = GeniePersonality()
    
    async def handle_message(
        self,
        student_id: str,
        message: str,
        student_state: Dict,
        db
    ) -> Dict:
        """
        Main entry point for Genie interactions
        
        Returns:
        {
            "response": "Genie's message",
            "mood": "current mood",
            "action": "action type",
            "data": {...}  # Additional data (questions, explanations, etc.)
        }
        """
        # Get RAG context
        rag_context = rag_memory.get_student_context(student_id)
        
        # Ask PlannerAI to decide next action
        conversation_context = f"Student asked: {message}"
        decision = planner_ai.decide_next_action(conversation_context, student_state)
        
        # Determine mood
        mood = self.personality.determine_mood(student_state)
        
        # Execute action based on decision
        action = decision.get("action", "teach")
        response_data = {}
        
        if action == "teach" and decision.get("use_teacher_ai", True):
            # Student needs teaching - use TeacherAI
            explanation = teacher_ai.explain_concept(
                concept=message,
                context=rag_context,
                student_level="high_school"
            )
            response = explanation
            response_data["explanation"] = explanation
        
        elif action == "question":
            # Genie asks questions to test understanding
            # Extract concept from message
            concept = message[:100]  # Simplified
            questions = teacher_ai.generate_concept_questions(concept, difficulty="medium")
            response = "Let me test your understanding:\n\n" + "\n".join([f"{i+1}. {q}" for i, q in enumerate(questions)])
            response_data["questions"] = questions
        
        elif action == "motivate":
            # Motivational response
            mood = "motivational"
            response = self.personality.get_mood_expression("motivational")
        
        elif action == "scold":
            # Scold the student
            mood = "strict"
            response = self.personality.get_mood_expression("strict")
        
        elif action == "praise":
            # Praise the student
            mood = "proud"
            response = self.personality.get_mood_expression("proud")
        
        elif action == "challenge":
            # Challenge the student
            response = "Prove it. Upload your notes or solve this problem."
            response_data["requires_proof"] = True
        
        else:
            # Default: general response
            response = "I'm here to help. What do you want to study today?"
        
        # Log interaction
        rag_memory.log_interaction(
            student_id=student_id,
            user_message=message,
            genie_response=response,
            genie_mood=mood
        )
        
        return {
            "response": response,
            "mood": mood,
            "action": action,
            "data": response_data
        }
    
    async def validate_study_proof(
        self,
        student_id: str,
        claimed_chapter: str,
        claimed_duration: int,
        proof_image_base64: str,
        student_state: Dict,
        db
    ) -> Dict:
        """
        Validate study proof by asking adaptive questions
        
        Returns:
        {
            "valid": True/False,
            "trust_adjustment": +/- value,
            "questions": [...],
            "genie_response": "...",
            "mood": "..."
        }
        """
        # Generate questions based on claimed chapter
        questions = teacher_ai.generate_concept_questions(
            concept=f"Chapter: {claimed_chapter}",
            difficulty="medium"
        )
        
        mood = self.personality.determine_mood(student_state)
        
        return {
            "valid": None,  # Will be determined after student answers
            "trust_adjustment": 0,
            "questions": questions,
            "genie_response": "Alright, prove you studied. Answer these questions:",
            "mood": mood
        }
    
    async def validate_answers(
        self,
        student_id: str,
        chapter: str,
        questions: List[str],
        answers: List[str],
        student_state: Dict
    ) -> Dict:
        """
        Validate student's answers to proof questions
        
        Returns:
        {
            "valid": True/False,
            "score": 0-100,
            "trust_adjustment": +/- value,
            "genie_response": "...",
            "mood": "..."
        }
        """
        # Simple validation: check answer length and relevance
        # In production, would use TeacherAI to grade answers
        
        score = 0
        for answer in answers:
            if len(answer) > 20:  # At least attempted
                score += 33.3
        
        valid = score >= 50
        trust_adjustment = 5 if valid else -5
        
        if valid:
            mood = "proud"
            response = f"Not bad. Score: {int(score)}/100. Trust increased."
        else:
            mood = "annoyed"
            response = f"Weak answers. Score: {int(score)}/100. Try harder next time."
        
        # Log the study session
        rag_memory.log_study_session(
            student_id=student_id,
            chapter=chapter,
            duration_minutes=0,  # Will be updated
            concepts_covered=[chapter],
            proof_provided=True
        )
        
        return {
            "valid": valid,
            "score": int(score),
            "trust_adjustment": trust_adjustment,
            "genie_response": response,
            "mood": mood
        }
    
    def get_daily_greeting(self, student_state: Dict) -> Dict:
        """Get daily greeting from Genie"""
        mood = self.personality.determine_mood(student_state)
        greeting = self.personality.get_mood_expression(mood)
        
        streak = student_state.get("streak", 0)
        if streak > 0:
            greeting += f" Streak: {streak} days. Keep going."
        
        return {
            "greeting": greeting,
            "mood": mood
        }


# Global instance
genie = GenieOrchestrator()
