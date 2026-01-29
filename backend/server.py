"""
FastAPI Backend for AI Study Companion (Genie)
Complete API for PDF processing, AI content generation, Genie interactions, and study tracking
"""

from fastapi import FastAPI, APIRouter, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from typing import List, Dict, Optional, Any
from datetime import datetime, timedelta
from pathlib import Path
import os
import logging
import uuid
import asyncio

# Import our services
from ai_services import teacher_ai, planner_ai
from pdf_processor import pdf_processor
from genie import genie
from rag_memory import rag_memory

# Load environment
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# FastAPI app
app = FastAPI(title="Genie Study Companion API", version="1.0.0")
api_router = APIRouter(prefix="/api")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ==================== MODELS ====================

class StudentProfile(BaseModel):
    student_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    student_class: int  # 8-12
    subjects: List[str]
    exam_dates: Dict[str, str] = Field(default_factory=dict)  # {subject: date}
    daily_study_hours: int = 2
    trust_score: int = 50  # 0-100
    streak: int = 0
    total_study_hours: float = 0
    weak_concepts: List[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_active: datetime = Field(default_factory=datetime.utcnow)


class StudentProfileCreate(BaseModel):
    name: str
    student_class: int
    subjects: List[str]
    exam_dates: Optional[Dict[str, str]] = None
    daily_study_hours: int = 2


class ChapterUpload(BaseModel):
    student_id: str
    chapter_name: str
    subject: str
    pdf_base64: str  # Base64 encoded PDF


class Chapter(BaseModel):
    chapter_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    student_id: str
    chapter_name: str
    subject: str
    extracted_text: str
    mindmap: Optional[Dict] = None
    summary: Optional[str] = None
    chunks: List[Dict] = Field(default_factory=list)
    processed: bool = False
    uploaded_at: datetime = Field(default_factory=datetime.utcnow)


class ChatMessage(BaseModel):
    student_id: str
    message: str


class ChatResponse(BaseModel):
    response: str
    mood: str
    action: str
    data: Dict = Field(default_factory=dict)


class StudyProof(BaseModel):
    student_id: str
    chapter_id: str
    chapter_name: str
    claimed_duration_minutes: int
    proof_image_base64: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class StudyProofValidation(BaseModel):
    proof_id: str
    answers: List[str]


class StudySession(BaseModel):
    session_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    student_id: str
    chapter_id: str
    chapter_name: str
    duration_minutes: int
    concepts_covered: List[str]
    proof_validated: bool = False
    validation_score: Optional[int] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ==================== HELPER FUNCTIONS ====================

async def get_student(student_id: str) -> Optional[Dict]:
    """Get student profile from database"""
    student = await db.students.find_one({"student_id": student_id})
    return student


async def update_student(student_id: str, updates: Dict):
    """Update student profile"""
    await db.students.update_one(
        {"student_id": student_id},
        {"$set": {**updates, "last_active": datetime.utcnow()}}
    )


async def get_student_state(student_id: str) -> Dict:
    """Get comprehensive student state for Genie"""
    student = await get_student(student_id)
    if not student:
        return {}
    
    return {
        "trust_score": student.get("trust_score", 50),
        "streak": student.get("streak", 0),
        "weak_concepts": student.get("weak_concepts", []),
        "last_study": student.get("last_active", "Unknown"),
        "missed_goals_count": student.get("missed_goals_count", 0)
    }


# ==================== API ENDPOINTS ====================

@api_router.get("/")
async def root():
    return {
        "message": "Genie Study Companion API",
        "version": "1.0.0",
        "status": "running"
    }


@api_router.post("/student/profile", response_model=StudentProfile)
async def create_student_profile(profile: StudentProfileCreate):
    """Create a new student profile"""
    try:
        student_data = StudentProfile(
            name=profile.name,
            student_class=profile.student_class,
            subjects=profile.subjects,
            exam_dates=profile.exam_dates or {},
            daily_study_hours=profile.daily_study_hours
        )
        
        await db.students.insert_one(student_data.dict())
        logger.info(f"Created student profile: {student_data.student_id}")
        
        return student_data
    except Exception as e:
        logger.error(f"Error creating student profile: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/student/{student_id}", response_model=StudentProfile)
async def get_student_profile(student_id: str):
    """Get student profile"""
    student = await get_student(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return StudentProfile(**student)


@api_router.post("/pdf/upload")
async def upload_pdf(upload: ChapterUpload):
    """
    Upload and process a PDF chapter
    - Extracts text
    - Chunks if necessary
    - Generates mind maps for each chunk
    - Generates summary
    - Merges mind maps and summaries
    """
    try:
        logger.info(f"Processing PDF: {upload.chapter_name}")
        
        # Extract text from PDF
        extracted_text = pdf_processor.extract_text_from_base64(upload.pdf_base64)
        logger.info(f"Extracted {len(extracted_text)} characters")
        
        # Check if chunking is needed
        needs_chunking = pdf_processor.needs_chunking(extracted_text)
        
        if needs_chunking:
            logger.info("Large PDF detected - chunking...")
            chunks = pdf_processor.intelligent_chunk(extracted_text)
            logger.info(f"Created {len(chunks)} chunks")
            
            # Process each chunk
            chunk_mindmaps = []
            chunk_summaries = []
            
            for chunk in chunks:
                logger.info(f"Processing chunk {chunk['chunk_id']}/{len(chunks)}")
                
                # Generate mind map for chunk
                mindmap = teacher_ai.generate_mindmap(
                    text_chunk=chunk['text'],
                    chapter_name=f"{upload.chapter_name} - Part {chunk['chunk_id']}"
                )
                chunk_mindmaps.append(mindmap)
                
                # Generate summary for chunk
                summary = teacher_ai.generate_summary(
                    text_chunk=chunk['text'],
                    chapter_name=f"{upload.chapter_name} - Part {chunk['chunk_id']}"
                )
                chunk_summaries.append(summary)
                
                # Small delay to avoid rate limits
                await asyncio.sleep(0.5)
            
            # Merge mind maps (simplified - take first one as base, append others)
            merged_mindmap = chunk_mindmaps[0]
            for i, mm in enumerate(chunk_mindmaps[1:], 1):
                if "mindmap_tree" in mm and "nodes" in mm["mindmap_tree"]:
                    merged_mindmap["mindmap_tree"]["nodes"].extend(mm["mindmap_tree"]["nodes"])
            
            # Merge summaries
            merged_summary = "\n\n=== PART 1 ===\n" + chunk_summaries[0]
            for i, summary in enumerate(chunk_summaries[1:], 2):
                merged_summary += f"\n\n=== PART {i} ===\n{summary}"
            
            final_mindmap = merged_mindmap
            final_summary = merged_summary
            
        else:
            logger.info("Small PDF - processing directly...")
            
            # Generate mind map
            final_mindmap = teacher_ai.generate_mindmap(
                text_chunk=extracted_text,
                chapter_name=upload.chapter_name
            )
            
            # Generate summary
            final_summary = teacher_ai.generate_summary(
                text_chunk=extracted_text,
                chapter_name=upload.chapter_name
            )
        
        # Save chapter to database
        chapter_data = Chapter(
            student_id=upload.student_id,
            chapter_name=upload.chapter_name,
            subject=upload.subject,
            extracted_text=extracted_text[:10000],  # Store first 10k chars
            mindmap=final_mindmap,
            summary=final_summary,
            chunks=chunks if needs_chunking else [],
            processed=True
        )
        
        await db.chapters.insert_one(chapter_data.dict())
        logger.info(f"Saved chapter: {chapter_data.chapter_id}")
        
        return {
            "success": True,
            "chapter_id": chapter_data.chapter_id,
            "chapter_name": upload.chapter_name,
            "mindmap": final_mindmap,
            "summary": final_summary,
            "text_length": len(extracted_text),
            "chunks_created": len(chunks) if needs_chunking else 1
        }
        
    except Exception as e:
        logger.error(f"Error processing PDF: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/chapters/{student_id}")
async def get_chapters(student_id: str):
    """Get all chapters for a student"""
    chapters = await db.chapters.find({"student_id": student_id}).to_list(100)
    return {
        "chapters": [
            {
                "chapter_id": ch["chapter_id"],
                "chapter_name": ch["chapter_name"],
                "subject": ch["subject"],
                "uploaded_at": ch["uploaded_at"],
                "processed": ch.get("processed", False)
            }
            for ch in chapters
        ]
    }


@api_router.get("/chapters/{student_id}/{chapter_id}/mindmap")
async def get_chapter_mindmap(student_id: str, chapter_id: str):
    """Get mind map for a chapter"""
    chapter = await db.chapters.find_one({"chapter_id": chapter_id, "student_id": student_id})
    if not chapter:
        raise HTTPException(status_code=404, detail="Chapter not found")
    
    return {
        "chapter_name": chapter["chapter_name"],
        "mindmap": chapter.get("mindmap", {})
    }


@api_router.get("/chapters/{student_id}/{chapter_id}/summary")
async def get_chapter_summary(student_id: str, chapter_id: str):
    """Get summary for a chapter"""
    chapter = await db.chapters.find_one({"chapter_id": chapter_id, "student_id": student_id})
    if not chapter:
        raise HTTPException(status_code=404, detail="Chapter not found")
    
    return {
        "chapter_name": chapter["chapter_name"],
        "summary": chapter.get("summary", "")
    }


@api_router.post("/chat", response_model=ChatResponse)
async def chat_with_genie(message: ChatMessage):
    """
    Chat with Genie
    Genie orchestrates the conversation using PlannerAI and TeacherAI
    """
    try:
        # Get student state
        student_state = await get_student_state(message.student_id)
        
        # Genie handles the message
        response = await genie.handle_message(
            student_id=message.student_id,
            message=message.message,
            student_state=student_state,
            db=db
        )
        
        return ChatResponse(**response)
        
    except Exception as e:
        logger.error(f"Error in chat: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/study/proof")
async def submit_study_proof(proof: StudyProof):
    """
    Submit study proof
    Genie will ask questions to validate
    """
    try:
        student_state = await get_student_state(proof.student_id)
        
        # Validate proof
        validation = await genie.validate_study_proof(
            student_id=proof.student_id,
            claimed_chapter=proof.chapter_name,
            claimed_duration=proof.claimed_duration_minutes,
            proof_image_base64=proof.proof_image_base64 or "",
            student_state=student_state,
            db=db
        )
        
        # Save proof to database
        proof_data = {
            "proof_id": str(uuid.uuid4()),
            "student_id": proof.student_id,
            "chapter_id": proof.chapter_id,
            "chapter_name": proof.chapter_name,
            "claimed_duration_minutes": proof.claimed_duration_minutes,
            "questions": validation["questions"],
            "validated": False,
            "timestamp": datetime.utcnow()
        }
        
        await db.study_proofs.insert_one(proof_data)
        
        return {
            "proof_id": proof_data["proof_id"],
            "questions": validation["questions"],
            "genie_response": validation["genie_response"],
            "mood": validation["mood"]
        }
        
    except Exception as e:
        logger.error(f"Error submitting proof: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/study/proof/validate")
async def validate_study_proof_answers(validation: StudyProofValidation):
    """Validate student answers to proof questions"""
    try:
        # Get proof
        proof = await db.study_proofs.find_one({"proof_id": validation.proof_id})
        if not proof:
            raise HTTPException(status_code=404, detail="Proof not found")
        
        student_state = await get_student_state(proof["student_id"])
        
        # Validate answers
        result = await genie.validate_answers(
            student_id=proof["student_id"],
            chapter=proof["chapter_name"],
            questions=proof["questions"],
            answers=validation.answers,
            student_state=student_state
        )
        
        # Update proof
        await db.study_proofs.update_one(
            {"proof_id": validation.proof_id},
            {"$set": {
                "validated": True,
                "validation_score": result["score"],
                "answers": validation.answers
            }}
        )
        
        # Update student trust score
        student = await get_student(proof["student_id"])
        new_trust = max(0, min(100, student["trust_score"] + result["trust_adjustment"]))
        await update_student(proof["student_id"], {"trust_score": new_trust})
        
        # Log study session if valid
        if result["valid"]:
            session_data = StudySession(
                student_id=proof["student_id"],
                chapter_id=proof["chapter_id"],
                chapter_name=proof["chapter_name"],
                duration_minutes=proof["claimed_duration_minutes"],
                concepts_covered=[proof["chapter_name"]],
                proof_validated=True,
                validation_score=result["score"]
            )
            await db.study_sessions.insert_one(session_data.dict())
        
        return result
        
    except Exception as e:
        logger.error(f"Error validating proof: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/study/history/{student_id}")
async def get_study_history(student_id: str, limit: int = 50):
    """Get student's study history"""
    sessions = await db.study_sessions.find(
        {"student_id": student_id}
    ).sort("timestamp", -1).limit(limit).to_list(limit)
    
    return {
        "sessions": [
            {
                "session_id": s["session_id"],
                "chapter_name": s["chapter_name"],
                "duration_minutes": s["duration_minutes"],
                "timestamp": s["timestamp"],
                "proof_validated": s.get("proof_validated", False),
                "validation_score": s.get("validation_score")
            }
            for s in sessions
        ]
    }


@api_router.get("/genie/greeting/{student_id}")
async def get_daily_greeting(student_id: str):
    """Get daily greeting from Genie"""
    student_state = await get_student_state(student_id)
    greeting = genie.get_daily_greeting(student_state)
    return greeting


@api_router.get("/student/{student_id}/dashboard")
async def get_dashboard_data(student_id: str):
    """Get comprehensive dashboard data"""
    student = await get_student(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    
    # Get recent sessions
    recent_sessions = await db.study_sessions.find(
        {"student_id": student_id}
    ).sort("timestamp", -1).limit(10).to_list(10)
    
    # Get chapters
    chapters = await db.chapters.find({"student_id": student_id}).to_list(50)
    
    # Calculate stats
    total_chapters = len(chapters)
    total_sessions = len(recent_sessions)
    total_study_minutes = sum(s.get("duration_minutes", 0) for s in recent_sessions)
    
    return {
        "student": {
            "name": student["name"],
            "class": student["student_class"],
            "trust_score": student.get("trust_score", 50),
            "streak": student.get("streak", 0),
            "weak_concepts": student.get("weak_concepts", [])
        },
        "stats": {
            "total_chapters": total_chapters,
            "total_sessions": total_sessions,
            "total_study_hours": round(total_study_minutes / 60, 1)
        },
        "recent_sessions": [
            {
                "chapter_name": s["chapter_name"],
                "duration_minutes": s["duration_minutes"],
                "timestamp": s["timestamp"]
            }
            for s in recent_sessions[:5]
        ]
    }


# Include router
app.include_router(api_router)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
