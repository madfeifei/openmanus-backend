"""
OpenManus Backend API Server
Simplified FastAPI server with OpenAI integration
"""
import asyncio
import json
import logging
import os
from datetime import datetime
from typing import Dict, List, Optional
from uuid import uuid4

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Environment variables
DATABASE_URL = os.getenv("DATABASE_URL")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
PORT = int(os.getenv("PORT", 8000))
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "*").split(",")

# Initialize OpenAI client if API key is available
openai_client = None
if OPENAI_API_KEY:
    try:
        from openai import AsyncOpenAI
        openai_client = AsyncOpenAI(api_key=OPENAI_API_KEY)
        logger.info("OpenAI client initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize OpenAI client: {e}")

# Database connection (placeholder for now)
db_connected = False
if DATABASE_URL:
    try:
        # TODO: Initialize database connection
        logger.info(f"Database URL configured: {DATABASE_URL[:20]}...")
        db_connected = True
    except Exception as e:
        logger.error(f"Failed to connect to database: {e}")

# Create FastAPI app
app = FastAPI(title="OpenManus Backend API", version="2.0.0")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS if ALLOWED_ORIGINS != ["*"] else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory task storage
tasks: Dict[str, dict] = {}
active_connections: List[WebSocket] = []


# Data models
class TaskRequest(BaseModel):
    prompt: str
    task_id: Optional[str] = None


class TaskResponse(BaseModel):
    task_id: str
    status: str
    message: str


class TaskStatus(BaseModel):
    task_id: str
    status: str
    created_at: str
    completed_at: Optional[str] = None
    result: Optional[str] = None
    error: Optional[str] = None


# Routes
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
    """Health check endpoint with environment status"""
    return {
        "status": "healthy",
        "database": "connected" if db_connected else "disconnected",
        "openai": "configured" if openai_client else "not_configured",
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.post("/api/tasks", response_model=TaskResponse)
async def create_task(request: TaskRequest):
    """Create a new task (non-blocking)"""
    task_id = request.task_id or str(uuid4())
    
    # Store task
    tasks[task_id] = {
        "task_id": task_id,
        "status": "pending",
        "created_at": datetime.utcnow().isoformat(),
        "prompt": request.prompt,
    }
    
    # Start task in background
    asyncio.create_task(execute_task(task_id, request.prompt))
    
    return TaskResponse(
        task_id=task_id,
        status="pending",
        message="Task created successfully",
    )


@app.get("/api/tasks/{task_id}", response_model=TaskStatus)
async def get_task_status(task_id: str):
    """Get task status"""
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task = tasks[task_id]
    return TaskStatus(
        task_id=task["task_id"],
        status=task["status"],
        created_at=task["created_at"],
        completed_at=task.get("completed_at"),
        result=task.get("result"),
        error=task.get("error"),
    )


@app.get("/api/tasks", response_model=List[TaskStatus])
async def list_tasks():
    """List all tasks"""
    return [
        TaskStatus(
            task_id=task["task_id"],
            status=task["status"],
            created_at=task["created_at"],
            completed_at=task.get("completed_at"),
            result=task.get("result"),
            error=task.get("error"),
        )
        for task in tasks.values()
    ]



@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time communication"""
    await websocket.accept()
    active_connections.append(websocket)
    logger.info(f"WebSocket connection established. Total connections: {len(active_connections)}")
    
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_text()
            message = json.loads(data)
            
            logger.info(f"Received WebSocket message: {message.get('type')}")
            
            if message.get("type") == "task":
                # Create and execute task
                task_id = str(uuid4())
                prompt = message.get("prompt", "")
                
                # Send task started message
                await websocket.send_json({
                    "type": "task_started",
                    "task_id": task_id,
                    "timestamp": datetime.utcnow().isoformat(),
                })
                
                # Execute task and stream results
                await execute_task_with_websocket(task_id, prompt, websocket)
            
            elif message.get("type") == "ping":
                # Respond to ping
                await websocket.send_json({
                    "type": "pong",
                    "timestamp": datetime.utcnow().isoformat(),
                })
    
    except WebSocketDisconnect:
        active_connections.remove(websocket)
        logger.info(f"WebSocket connection closed. Total connections: {len(active_connections)}")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        active_connections.remove(websocket)


@app.websocket("/ws")
async def websocket_root(websocket: WebSocket):
    await _ws_handler(websocket)

@app.websocket("/ws/tasks")
async def websocket_tasks(websocket: WebSocket):
    await _ws_handler(websocket)

@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    await _ws_handler(websocket)
    

async def execute_task(task_id: str, prompt: str):
    """Execute a task in the background"""
    try:
        tasks[task_id]["status"] = "running"
        
        # Simulate AI processing
        if openai_client:
            result = await call_openai(prompt)
        else:
            result = f"Echo: {prompt} (OpenAI not configured - this is a demo response)"
        
        tasks[task_id]["status"] = "completed"
        tasks[task_id]["completed_at"] = datetime.utcnow().isoformat()
        tasks[task_id]["result"] = result
        
    except Exception as e:
        logger.error(f"Task {task_id} failed: {e}")
        tasks[task_id]["status"] = "failed"
        tasks[task_id]["completed_at"] = datetime.utcnow().isoformat()
        tasks[task_id]["error"] = str(e)


async def execute_task_with_websocket(task_id: str, prompt: str, websocket: WebSocket):
    """Execute a task and stream results via WebSocket"""
    try:
        # Send status update
        await websocket.send_json({
            "type": "status",
            "message": "Processing your request...",
            "timestamp": datetime.utcnow().isoformat(),
        })
        
        # Call OpenAI or use demo response
        if openai_client:
            result = await call_openai_streaming(prompt, websocket)
        else:
            result = f"Demo response: I received your message '{prompt}'. OpenAI API is not configured, so this is a placeholder response. Please add OPENAI_API_KEY to enable real AI conversations."
            await websocket.send_json({
                "type": "log",
                "message": result,
                "timestamp": datetime.utcnow().isoformat(),
            })
        
        # Send completion message
        await websocket.send_json({
            "type": "task_completed",
            "task_id": task_id,
            "result": result,
            "timestamp": datetime.utcnow().isoformat(),
        })
        
    except Exception as e:
        logger.error(f"Task {task_id} failed: {e}")
        await websocket.send_json({
            "type": "task_failed",
            "task_id": task_id,
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat(),
        })


async def call_openai(prompt: str) -> str:
    """Call OpenAI API"""
    try:
        response = await openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a helpful AI assistant."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=1000,
        )
        return response.choices[0].message.content
    except Exception as e:
        logger.error(f"OpenAI API error: {e}")
        return f"Error calling OpenAI API: {str(e)}"


async def call_openai_streaming(prompt: str, websocket: WebSocket) -> str:
    """Call OpenAI API with streaming"""
    try:
        full_response = ""
        stream = await openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a helpful AI assistant."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=1000,
            stream=True,
        )
        
        async for chunk in stream:
            if chunk.choices[0].delta.content:
                content = chunk.choices[0].delta.content
                full_response += content
                await websocket.send_json({
                    "type": "log",
                    "message": content,
                    "timestamp": datetime.utcnow().isoformat(),
                })
        
        return full_response
    except Exception as e:
        logger.error(f"OpenAI API streaming error: {e}")
        error_msg = f"Error calling OpenAI API: {str(e)}"
        await websocket.send_json({
            "type": "log",
            "message": error_msg,
            "timestamp": datetime.utcnow().isoformat(),
        })
        return error_msg


if __name__ == "__main__":
    import uvicorn
    
    logger.info(f"Starting server on port {PORT}")
    logger.info(f"Database configured: {bool(DATABASE_URL)}")
    logger.info(f"OpenAI configured: {bool(OPENAI_API_KEY)}")
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=PORT,
        reload=False,
    )
