# OpenManus Backend API

FastAPI backend service that wraps OpenManus agent functionality with REST and WebSocket support.

## Features

- **REST API**: Submit and manage tasks asynchronously
- **WebSocket**: Real-time streaming of agent execution
- **Task Management**: Track task status and results
- **CORS Support**: Configurable for frontend integration

## API Endpoints

### REST API

- `GET /` - API information
- `GET /health` - Health check
- `POST /api/tasks` - Create a new task
- `GET /api/tasks/{task_id}` - Get task status
- `GET /api/tasks` - List all tasks

### WebSocket

- `WS /ws/tasks` - Real-time task execution with streaming logs

## Local Development

### Prerequisites

- Python 3.12+
- OpenAI API key

### Setup

1. Clone OpenManus:
```bash
git clone https://github.com/FoundationAgents/OpenManus.git
cd OpenManus
pip install -r requirements.txt
cd ..
```

2. Install backend dependencies:
```bash
pip install -r requirements.txt
```

3. Configure environment:
```bash
cp .env.example .env
# Edit .env and add your API keys
```

4. Create OpenManus config:
```bash
mkdir -p OpenManus/config
cp OpenManus/config/config.example.toml OpenManus/config/config.toml
# Edit config.toml and add your API keys
```

5. Run the server:
```bash
python main.py
```

The API will be available at `http://localhost:8000`

## Deployment

### Railway

1. Install Railway CLI:
```bash
npm install -g @railway/cli
```

2. Login and deploy:
```bash
railway login
railway init
railway up
```

3. Set environment variables in Railway dashboard:
- `OPENAI_API_KEY`
- `ANTHROPIC_API_KEY` (optional)

### Render

1. Create a new Web Service on Render
2. Connect your GitHub repository
3. Render will automatically detect the `render.yaml` configuration
4. Set environment variables in Render dashboard

### Docker

Build and run with Docker:

```bash
docker build -t openmanus-backend .
docker run -p 8000:8000 \
  -e OPENAI_API_KEY=your-key \
  openmanus-backend
```

## Configuration

### Environment Variables

- `PORT` - Server port (default: 8000)
- `HOST` - Server host (default: 0.0.0.0)
- `OPENAI_API_KEY` - OpenAI API key (required)
- `ANTHROPIC_API_KEY` - Anthropic API key (optional)
- `ALLOWED_ORIGINS` - CORS allowed origins

### OpenManus Configuration

Edit `OpenManus/config/config.toml`:

```toml
[llm]
model = "gpt-4o"
base_url = "https://api.openai.com/v1"
api_key = "sk-..."
max_tokens = 4096
temperature = 0.0
```

## Usage Examples

### REST API

Create a task:
```bash
curl -X POST http://localhost:8000/api/tasks \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Create a Python script to analyze CSV data"}'
```

Check task status:
```bash
curl http://localhost:8000/api/tasks/{task_id}
```

### WebSocket

Connect with JavaScript:
```javascript
const ws = new WebSocket('ws://localhost:8000/ws/tasks');

ws.onopen = () => {
  ws.send(JSON.stringify({
    prompt: 'Create a Python script to analyze CSV data',
    task_id: 'optional-task-id'
  }));
};

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log(data.type, data);
};
```

## License

MIT
