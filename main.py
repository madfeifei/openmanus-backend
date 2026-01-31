"""
OpenManus Backend API Server
FastAPI server that wraps OpenManus agent functionality with REST and WebSocket support.
"""
import asyncio
import json
import logging
import os
import sys
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, List, Optional
from uuid import uuid4

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Add OpenManus to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "OpenManus"))

from app.agent.manus import Manus
from app.logger import logger as manus_logger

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


# In-memory task storage (replace with database in production)
tasks: Dict[str, TaskStatus] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager for FastAPI app"""
    logger.info("Starting OpenManus Backend API Server...")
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
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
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
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat()}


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
    """Execute OpenManus task"""
    try:
        logger.info(f"Starting task {task_id} with prompt: {prompt}")
        tasks[task_id].status = "running"
        
        # Create and run Manus agent
        agent = await Manus.create()
        try:
            result = await agent.run(prompt)
            
            tasks[task_id].status = "completed"
            tasks[task_id].completed_at = datetime.utcnow().isoformat()
            tasks[task_id].result = str(result)
            
            logger.info(f"Task {task_id} completed successfully")
        finally:
            await agent.cleanup()
            
    except Exception as e:
        logger.error(f"Task {task_id} failed: {str(e)}")
        tasks[task_id].status = "failed"
        tasks[task_id].completed_at = datetime.utcnow().isoformat()
        tasks[task_id].error = str(e)


@app.websocket("/ws/tasks")
async def websocket_task_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time task execution"""
    await websocket.accept()
    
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
                # Create custom logger that sends to WebSocket
                class WebSocketHandler(logging.Handler):
                    def __init__(self, ws: WebSocket):
                        super().__init__()
                        self.ws = ws
                    
                    def emit(self, record):
                        try:
                            msg = self.format(record)
                            asyncio.create_task(self.ws.send_json({
                                "type": "log",
                                "level": record.levelname,
                                "message": msg,
                                "timestamp": datetime.utcnow().isoformat(),
                            }))
                        except Exception:
                            pass
                
                # Add WebSocket handler to Manus logger
                ws_handler = WebSocketHandler(websocket)
                ws_handler.setLevel(logging.INFO)
                manus_logger.add(ws_handler)
                
                # Create and run Manus agent
                agent = await Manus.create()
                try:
                    await websocket.send_json({
                        "type": "status",
                        "message": "Agent initialized, processing request...",
                        "timestamp": datetime.utcnow().isoformat(),
                    })
                    
                    result = await agent.run(prompt)
                    
                    await websocket.send_json({
                        "type": "task_completed",
                        "task_id": task_id,
                        "result": str(result),
                        "timestamp": datetime.utcnow().isoformat(),
                    })
                finally:
                    await agent.cleanup()
                    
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
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=True,
        log_level="info",
    )
