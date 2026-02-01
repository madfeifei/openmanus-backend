"""
OpenManus Backend API Server
FastAPI server that provides a web interface for AI agent functionality.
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

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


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


# In-memory task storage
tasks: Dict[str, TaskStatus] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager for FastAPI app"""
    logger.info("Starting OpenManus Backend API Server...")
    logger.info(f"Server running on port {os.environ.get('PORT', 8000)}")
    yield
    logger.info("Shutting down OpenManus Backend API Server...")


# Initialize FastAPI app
app = FastAPI(
    title="OpenManus Backend API",
    description="Backend API for OpenManus AI Agent",
    version="1.0.0",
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


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "name": "OpenManus Backend API",
        "version": "1.0.0",
        "status": "running",
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "environment": {
            "port": os.environ.get("PORT", "8000"),
            "openai_configured": bool(os.environ.get("OPENAI_API_KEY")),
        }
    }


@app.post("/api/tasks", response_model=TaskResponse)
async def create_task(request: TaskRequest):
    """Create a new task (non-blocking)"""
    task_id = request.task_id or str(uuid4())
    
    # Store task
    tasks[task_id] = TaskStatus(
        task_id=task_id,
        status="pending",
        created_at=datetime.utcnow().isoformat(),
    )
    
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
    
    return tasks[task_id]


@app.get("/api/tasks", response_model=List[TaskStatus])
async def list_tasks():
    """List all tasks"""
    return list(tasks.values())


async def execute_task(task_id: str, prompt: str):
    """Execute AI task - placeholder implementation"""
    try:
        logger.info(f"Starting task {task_id} with prompt: {prompt}")
        tasks[task_id].status = "running"
        
        # Simulate processing
        await asyncio.sleep(2)
        
        # Mock response
        result = f"Task processed: {prompt}\n\nThis is a demo response. To enable full OpenManus functionality, please configure the backend with OpenManus integration."
        
        tasks[task_id].status = "completed"
        tasks[task_id].completed_at = datetime.utcnow().isoformat()
        tasks[task_id].result = result
        
        logger.info(f"Task {task_id} completed successfully")
            
    except Exception as e:
        logger.error(f"Task {task_id} failed: {str(e)}")
        tasks[task_id].status = "failed"
        tasks[task_id].completed_at = datetime.utcnow().isoformat()
        tasks[task_id].error = str(e)


@app.websocket("/ws/tasks")
async def websocket_task_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time task execution"""
    await websocket.accept()
    logger.info("WebSocket client connected")
    
    try:
        while True:
            # Receive task request
            data = await websocket.receive_text()
            request_data = json.loads(data)
            
            prompt = request_data.get("prompt")
            task_id = request_data.get("task_id", str(uuid4()))
            
            if not prompt:
                await websocket.send_json({
                    "type": "error",
                    "message": "Prompt is required",
                })
                continue
            
            # Send task started message
            await websocket.send_json({
                "type": "task_started",
                "task_id": task_id,
                "timestamp": datetime.utcnow().isoformat(),
            })
            
            try:
                # Send status update
                await websocket.send_json({
                    "type": "status",
                    "message": "Processing your request...",
                    "timestamp": datetime.utcnow().isoformat(),
                })
                
                # Simulate processing
                await asyncio.sleep(2)
                
                # Send result
                result = f"Processed: {prompt}\n\nThis is a demo response from the OpenManus backend. The service is running successfully!"
                
                await websocket.send_json({
                    "type": "task_completed",
                    "task_id": task_id,
                    "result": result,
                    "timestamp": datetime.utcnow().isoformat(),
                })
                    
            except Exception as e:
                logger.error(f"WebSocket task failed: {str(e)}")
                await websocket.send_json({
                    "type": "task_failed",
                    "task_id": task_id,
                    "error": str(e),
                    "timestamp": datetime.utcnow().isoformat(),
                })
                
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
    except Exception as e:
        logger.error(f"WebSocket error: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    
    port = int(os.environ.get("PORT", 8000))
    logger.info(f"Starting server on 0.0.0.0:{port}")
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        log_level="info",
    )
