"""
OpenManus Backend API Server
FastAPI server with OpenAI integration and PostgreSQL database support.
"""
import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, List, Optional
from uuid import uuid4

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import openai
from sqlalchemy import create_engine, Column, String, DateTime, Text, Integer
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import NullPool

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Database setup
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./openmanus.db")
# Fix postgres:// to postgresql:// for SQLAlchemy
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

# Create engine with appropriate settings
if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    engine = create_engine(DATABASE_URL, poolclass=NullPool)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# Database models
class ChatSession(Base):
    __tablename__ = "chat_sessions"
    
    id = Column(String, primary_key=True, index=True)
    title = Column(String, default="New Chat")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    
    id = Column(String, primary_key=True, index=True)
    session_id = Column(String, index=True)
    role = Column(String)  # 'user' or 'assistant'
    content = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


# Pydantic models
class MessageRequest(BaseModel):
    session_id: Optional[str] = None
    message: str


class MessageResponse(BaseModel):
    session_id: str
    message_id: str
    role: str
    content: str
    timestamp: str


class SessionInfo(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    message_count: int


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager for FastAPI app"""
    logger.info("Starting OpenManus Backend API Server...")
    
    # Create database tables
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created")
    
    # Initialize OpenAI client
    api_key = os.environ.get("OPENAI_API_KEY")
    if api_key:
        openai.api_key = api_key
        logger.info("OpenAI API key configured")
    else:
        logger.warning("OPENAI_API_KEY not set - AI features will use mock responses")
    
    yield
    logger.info("Shutting down OpenManus Backend API Server...")


# Initialize FastAPI app
app = FastAPI(
    title="OpenManus Backend API",
    description="Backend API for OpenManus AI Agent with database persistence",
    version="2.0.0",
    lifespan=lifespan,
)

# Configure CORS
allowed_origins = os.environ.get("ALLOWED_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    """Get database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "name": "OpenManus Backend API",
        "version": "2.0.0",
        "status": "running",
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    db = next(get_db())
    try:
        # Test database connection
        db.execute("SELECT 1")
        db_status = "connected"
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        db_status = "disconnected"
    
    return {
        "status": "healthy",
        "database": db_status,
        "openai": "configured" if os.environ.get("OPENAI_API_KEY") else "not_configured",
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.get("/api/sessions", response_model=List[SessionInfo])
async def list_sessions():
    """List all chat sessions"""
    db = next(get_db())
    sessions = db.query(ChatSession).order_by(ChatSession.updated_at.desc()).all()
    
    result = []
    for session in sessions:
        message_count = db.query(ChatMessage).filter(ChatMessage.session_id == session.id).count()
        result.append(SessionInfo(
            id=session.id,
            title=session.title,
            created_at=session.created_at.isoformat(),
            updated_at=session.updated_at.isoformat(),
            message_count=message_count,
        ))
    
    return result


@app.get("/api/sessions/{session_id}/messages")
async def get_session_messages(session_id: str):
    """Get all messages in a session"""
    db = next(get_db())
    
    # Check if session exists
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Get messages
    messages = db.query(ChatMessage).filter(
        ChatMessage.session_id == session_id
    ).order_by(ChatMessage.created_at).all()
    
    return {
        "session_id": session_id,
        "messages": [
            {
                "id": msg.id,
                "role": msg.role,
                "content": msg.content,
                "timestamp": msg.created_at.isoformat(),
            }
            for msg in messages
        ]
    }


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str):
    """Delete a chat session and all its messages"""
    db = next(get_db())
    
    # Delete messages first
    db.query(ChatMessage).filter(ChatMessage.session_id == session_id).delete()
    
    # Delete session
    deleted = db.query(ChatSession).filter(ChatSession.id == session_id).delete()
    db.commit()
    
    if deleted == 0:
        raise HTTPException(status_code=404, detail="Session not found")
    
    return {"message": "Session deleted successfully"}


async def generate_ai_response(messages: List[Dict[str, str]]) -> str:
    """Generate AI response using OpenAI API"""
    api_key = os.environ.get("OPENAI_API_KEY")
    
    if not api_key:
        # Return mock response if API key not configured
        return "I'm a demo AI assistant. To enable real AI responses, please configure the OPENAI_API_KEY environment variable in your Railway deployment."
    
    try:
        # Use gpt-4o-mini for cost optimization
        response = await openai.ChatCompletion.acreate(
            model="gpt-4o-mini",
            messages=messages,
            temperature=0.7,
            max_tokens=2000,
        )
        
        return response.choices[0].message.content
    except Exception as e:
        logger.error(f"OpenAI API error: {e}")
        return f"Error generating AI response: {str(e)}"


@app.websocket("/ws/chat")
async def websocket_chat_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time chat"""
    await websocket.accept()
    logger.info("WebSocket client connected")
    
    try:
        while True:
            # Receive message
            data = await websocket.receive_text()
            request_data = json.loads(data)
            
            session_id = request_data.get("session_id")
            user_message = request_data.get("message")
            
            if not user_message:
                await websocket.send_json({
                    "type": "error",
                    "message": "Message is required",
                })
                continue
            
            # Get database session
            db = next(get_db())
            
            # Create or get session
            if not session_id:
                session_id = str(uuid4())
                session = ChatSession(
                    id=session_id,
                    title=user_message[:50] + ("..." if len(user_message) > 50 else ""),
                )
                db.add(session)
                db.commit()
                
                await websocket.send_json({
                    "type": "session_created",
                    "session_id": session_id,
                    "timestamp": datetime.utcnow().isoformat(),
                })
            else:
                session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
                if not session:
                    await websocket.send_json({
                        "type": "error",
                        "message": "Session not found",
                    })
                    continue
            
            # Save user message
            user_msg_id = str(uuid4())
            user_msg = ChatMessage(
                id=user_msg_id,
                session_id=session_id,
                role="user",
                content=user_message,
            )
            db.add(user_msg)
            db.commit()
            
            # Send user message confirmation
            await websocket.send_json({
                "type": "message_saved",
                "message_id": user_msg_id,
                "role": "user",
                "content": user_message,
                "timestamp": user_msg.created_at.isoformat(),
            })
            
            # Get conversation history
            history = db.query(ChatMessage).filter(
                ChatMessage.session_id == session_id
            ).order_by(ChatMessage.created_at).all()
            
            messages = [
                {"role": msg.role, "content": msg.content}
                for msg in history
            ]
            
            # Send typing indicator
            await websocket.send_json({
                "type": "typing",
                "timestamp": datetime.utcnow().isoformat(),
            })
            
            # Generate AI response
            ai_response = await generate_ai_response(messages)
            
            # Save AI response
            ai_msg_id = str(uuid4())
            ai_msg = ChatMessage(
                id=ai_msg_id,
                session_id=session_id,
                role="assistant",
                content=ai_response,
            )
            db.add(ai_msg)
            
            # Update session timestamp
            session.updated_at = datetime.utcnow()
            db.commit()
            
            # Send AI response (stream it word by word for better UX)
            words = ai_response.split()
            for i, word in enumerate(words):
                await websocket.send_json({
                    "type": "response_chunk",
                    "message_id": ai_msg_id,
                    "content": word + " ",
                    "is_final": i == len(words) - 1,
                    "timestamp": datetime.utcnow().isoformat(),
                })
                await asyncio.sleep(0.05)  # Small delay for streaming effect
            
            # Send completion message
            await websocket.send_json({
                "type": "response_complete",
                "message_id": ai_msg_id,
                "role": "assistant",
                "content": ai_response,
                "timestamp": ai_msg.created_at.isoformat(),
            })
            
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
    except Exception as e:
        logger.error(f"WebSocket error: {str(e)}")
        try:
            await websocket.send_json({
                "type": "error",
                "message": str(e),
            })
        except:
            pass


if __name__ == "__main__":
    import uvicorn
    
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=True,
        log_level="info",
    )
