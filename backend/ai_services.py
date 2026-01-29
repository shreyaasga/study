"""
AI Services Module - Handles all AI interactions with Groq
Two-AI Architecture:
- Model #1 (Planner): Student memory, planning, decision-making
- Model #2 (Teacher): Content explanation, teaching
"""

import os
import json
from groq import Groq
from typing import Dict, List, Any, Optional
from dotenv import load_dotenv

load_dotenv()

class GroqAIService:
    def __init__(self):
        self.client = Groq(api_key=os.getenv("GROQ_API_KEY"))
        self.model = "openai/gpt-oss-20b"
    
    def _call_groq(self, messages: List[Dict], temperature: float = 0.7, max_tokens: int = 4000) -> str:
        """Base method to call Groq API"""
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens
            )
            return response.choices[0].message.content
        except Exception as e:
            raise Exception(f"Groq API Error: {str(e)}")


class TeacherAI(GroqAIService):
    """
    AI Model #2 - Teacher/Explainer
    Purpose: Teaching only, never manages goals or memory
    Responsibilities: Explain concepts, generate summaries, generate mind maps, ask questions
    """
    
    def generate_mindmap(self, text_chunk: str, chapter_name: str) -> Dict:
        """
        Generate mind map in strict tree format
        CRITICAL: Must return proper hierarchical tree, no prose
        """
        prompt = f"""You are an expert educational content structurer. Generate a mind map for this chapter content.

STRICT RULES:
1. Output ONLY a valid JSON object - no other text
2. Mind map must be a proper hierarchical tree
3. NO paragraphs, NO prose - only node labels
4. Minimum depth: 3 levels, Maximum depth: 5 levels
5. Each topic must have meaningful subtopics
6. Keep labels concise (max 8 words per node)

Chapter: {chapter_name}

Content:
{text_chunk[:8000]}

Return ONLY this JSON format (no markdown, no explanation):
{{
  "mindmap_tree": {{
    "chapter": "Chapter Name",
    "nodes": [
      {{
        "topic": "Topic 1",
        "children": [
          {{
            "subtopic": "Subtopic 1.1",
            "key_ideas": ["Idea A", "Idea B", "Idea C"]
          }}
        ]
      }}
    ]
  }}
}}"""
        
        messages = [{"role": "user", "content": prompt}]
        response = self._call_groq(messages, temperature=0.3, max_tokens=3000)
        
        # Parse and validate JSON
        try:
            # Clean response - remove markdown code blocks if present
            clean_response = response.strip()
            if clean_response.startswith("```"):
                clean_response = clean_response.split("```")[1]
                if clean_response.startswith("json"):
                    clean_response = clean_response[4:]
            clean_response = clean_response.strip()
            
            mindmap = json.loads(clean_response)
            
            # Validate structure
            if "mindmap_tree" not in mindmap:
                raise ValueError("Missing mindmap_tree key")
            if "nodes" not in mindmap["mindmap_tree"]:
                raise ValueError("Missing nodes in mindmap_tree")
            
            return mindmap
        except json.JSONDecodeError as e:
            raise Exception(f"Failed to parse mind map JSON: {str(e)}\nResponse: {response}")
    
    def generate_summary(self, text_chunk: str, chapter_name: str) -> str:
        """Generate exam-focused bullet-based summary"""
        prompt = f"""You are an expert teacher creating exam-focused study notes.

Chapter: {chapter_name}

Content:
{text_chunk[:8000]}

Create a comprehensive bullet-based summary optimized for high school exam preparation.

Rules:
1. Use clear bullet points (use • symbol)
2. Focus on key concepts, definitions, formulas
3. Include important facts and examples
4. Keep each point concise but complete
5. Organize by topics/sections
6. Highlight exam-relevant information

Return ONLY the summary text (no title, no preamble):"""
        
        messages = [{"role": "user", "content": prompt}]
        return self._call_groq(messages, temperature=0.4, max_tokens=2000)
    
    def explain_concept(self, concept: str, context: str, student_level: str = "high_school") -> str:
        """Explain a concept to the student"""
        prompt = f"""You are an expert teacher explaining concepts to {student_level} students.

Concept: {concept}
Context: {context}

Provide a clear, engaging explanation that:
1. Starts with a simple definition
2. Uses relatable examples
3. Breaks down complex ideas
4. Connects to real-world applications
5. Ends with a key takeaway

Keep it conversational and easy to understand."""
        
        messages = [{"role": "user", "content": prompt}]
        return self._call_groq(messages, temperature=0.6, max_tokens=1500)
    
    def generate_concept_questions(self, concept: str, difficulty: str = "medium") -> List[str]:
        """Generate questions to test concept understanding"""
        prompt = f"""Generate 3 {difficulty} difficulty questions to test understanding of: {concept}

Rules:
1. Questions should be concept-based, not trivial
2. Mix question types (MCQ, short answer, scenario)
3. Questions should make students think
4. Return as JSON array of strings

Return ONLY a JSON array like: ["Question 1?", "Question 2?", "Question 3?"]"""
        
        messages = [{"role": "user", "content": prompt}]
        response = self._call_groq(messages, temperature=0.5, max_tokens=800)
        
        try:
            # Clean and parse
            clean_response = response.strip()
            if clean_response.startswith("```"):
                clean_response = clean_response.split("```")[1]
                if clean_response.startswith("json"):
                    clean_response = clean_response[4:]
            clean_response = clean_response.strip()
            
            questions = json.loads(clean_response)
            return questions if isinstance(questions, list) else []
        except:
            # Fallback: split by newlines
            return [q.strip() for q in response.split("\n") if q.strip() and "?" in q][:3]


class PlannerAI(GroqAIService):
    """
    AI Model #1 - Student Memory & Planner
    Purpose: Tracking, planning, decision-making (NEVER teaches content)
    Responsibilities: Maintain student profile, identify weak areas, plan daily study, predict readiness
    """
    
    def analyze_student_progress(self, student_data: Dict, rag_context: str) -> Dict:
        """Analyze student progress and identify weak areas"""
        prompt = f"""You are an AI study planner analyzing student progress.

Student Data:
{json.dumps(student_data, indent=2)}

Study History & Memory:
{rag_context}

Analyze and return a JSON object with:
1. weak_concepts: List of concepts student struggles with
2. strong_concepts: List of concepts student has mastered
3. study_recommendations: List of specific study actions
4. streak_status: Commentary on study streak
5. trust_score_adjustment: +1, 0, or -1 based on recent activity

Return ONLY valid JSON (no markdown, no explanation):
{{
  "weak_concepts": ["concept1", "concept2"],
  "strong_concepts": ["concept3"],
  "study_recommendations": ["action1", "action2"],
  "streak_status": "status message",
  "trust_score_adjustment": 0
}}"""
        
        messages = [{"role": "user", "content": prompt}]
        response = self._call_groq(messages, temperature=0.3, max_tokens=1000)
        
        try:
            clean_response = response.strip()
            if clean_response.startswith("```"):
                clean_response = clean_response.split("```")[1]
                if clean_response.startswith("json"):
                    clean_response = clean_response[4:]
            clean_response = clean_response.strip()
            
            return json.loads(clean_response)
        except:
            # Fallback structure
            return {
                "weak_concepts": [],
                "strong_concepts": [],
                "study_recommendations": ["Review recent chapters"],
                "streak_status": "Keep going!",
                "trust_score_adjustment": 0
            }
    
    def create_daily_study_plan(self, student_data: Dict, weak_concepts: List[str], exam_dates: Dict) -> Dict:
        """Create personalized daily study plan"""
        prompt = f"""You are an AI study planner creating a daily study schedule.

Student: Class {student_data.get('class', 'N/A')}, Subjects: {', '.join(student_data.get('subjects', []))}
Weak Concepts: {', '.join(weak_concepts)}
Upcoming Exams: {json.dumps(exam_dates)}

Create a realistic daily study plan (1-3 hours).

Return ONLY valid JSON:
{{
  "daily_tasks": [
    {{"task": "Review Chapter X", "duration_minutes": 30, "priority": "high"}},
    {{"task": "Practice problems", "duration_minutes": 45, "priority": "medium"}}
  ],
  "focus_areas": ["area1", "area2"],
  "motivation_message": "Keep pushing!"
}}"""
        
        messages = [{"role": "user", "content": prompt}]
        response = self._call_groq(messages, temperature=0.4, max_tokens=1000)
        
        try:
            clean_response = response.strip()
            if clean_response.startswith("```"):
                clean_response = clean_response.split("```")[1]
                if clean_response.startswith("json"):
                    clean_response = clean_response[4:]
            clean_response = clean_response.strip()
            
            return json.loads(clean_response)
        except:
            return {
                "daily_tasks": [{"task": "Study your weakest topic", "duration_minutes": 60, "priority": "high"}],
                "focus_areas": weak_concepts[:3] if weak_concepts else ["Review recent chapters"],
                "motivation_message": "Let's make progress today!"
            }
    
    def decide_next_action(self, conversation_context: str, student_state: Dict) -> Dict:
        """Decide what action Genie should take next"""
        prompt = f"""You are Genie's decision-making system. Based on the conversation and student state, decide the next action.

Conversation:
{conversation_context}

Student State:
- Trust Score: {student_state.get('trust_score', 50)}/100
- Streak: {student_state.get('streak', 0)} days
- Weak Concepts: {len(student_state.get('weak_concepts', []))}
- Last Study: {student_state.get('last_study', 'Unknown')}

Decide the next action and return ONLY valid JSON:
{{
  "action": "teach|motivate|question|challenge|scold|praise",
  "reason": "brief reason",
  "mood": "proud|neutral|annoyed|strict",
  "use_teacher_ai": true/false,
  "specific_request": "what to ask teacher AI or do next"
}}"""
        
        messages = [{"role": "user", "content": prompt}]
        response = self._call_groq(messages, temperature=0.4, max_tokens=500)
        
        try:
            clean_response = response.strip()
            if clean_response.startswith("```"):
                clean_response = clean_response.split("```")[1]
                if clean_response.startswith("json"):
                    clean_response = clean_response[4:]
            clean_response = clean_response.strip()
            
            return json.loads(clean_response)
        except:
            return {
                "action": "teach",
                "reason": "Student asked a question",
                "mood": "neutral",
                "use_teacher_ai": True,
                "specific_request": "Explain the concept"
            }


# Initialize global instances
teacher_ai = TeacherAI()
planner_ai = PlannerAI()
