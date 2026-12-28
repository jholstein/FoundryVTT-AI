# Foundry VTT AI - Scene Generator

An AI-powered pipeline for generating Foundry VTT scenes from text prompts. This module automatically:
1. Generates images from text prompts using AI image models (DALL-E, Stability AI, or local models)
2. Detects edges/walls in the generated image
3. Imports the wall data into your Foundry VTT scene

## Architecture

The system uses a Docker-based microservices architecture with a coordinator hypervisor:

```
┌─────────────────────────────────────────────────────────────────┐
│                        Coordinator (Port 8000)                  │
│              Orchestrates AI pipeline & spawns agents           │
└─────────────────────────────────────────────────────────────────┘
                                    │
        ┌───────────────────────────┼───────────────────────────┐
        ▼                           ▼                           ▼
┌─────────────────┐     ┌──────────────────┐     ┌────────────────────┐
│   Image Gen     │     │  Edge Detection  │     │   Foundry Gateway  │
│   (Port 8001)   │     │  (Port 8002)     │     │   (Port 8003)      │
│  - DALL-E       │     │  - Canny Edge    │     │  - Scene Import    │
│  - Stability AI │     │  - Sobel Operator│     │  - API Gateway     │
│  - Stub Mode    │     │  - Line Detection│     │                    │
└─────────────────┘     └──────────────────┘     └────────────────────┘
```

## Prerequisites

- Docker and Docker Compose installed
- Foundry VTT instance running (default: http://localhost:3000)
- API keys (optional, for external models):
  - OpenAI API key (for DALL-E)
  - Stability AI API key (for Stable Diffusion)

## Quick Start

### 1. Clone and Configure

```bash
# Navigate to the project directory
cd /workspace/project/FoundryVTT-AI

# Copy environment file
cp .env.example .env
```

### 2. Start Services

```bash
# Start all services
docker-compose up -d

# Check status
docker-compose ps

# View logs
docker-compose logs -f
```

### 3. Configure Foundry VTT

1. Open Foundry VTT as GM
2. Go to Settings → System
3. Set the Coordinator URL to your Docker host IP (e.g., `http://localhost:8000`)
4. Select your default model (stub for testing)

### 4. Generate a Scene

1. Select a scene in the Scene Directory
2. Click the "AI Generator" button
3. Enter a prompt like "A medieval castle with stone walls"
4. Click "Generate Scene"
5. Wait for the pipeline to complete

## Pipeline Workflow

```
GM Prompt
    │
    ▼
┌──────────────────┐
│  Image Gen       │  ──> prompt → image
│  (Service 1)     │
└──────────────────┘
    │
    ▼
┌──────────────────┐
│  Edge Detection  │  ──> image → wall coordinates
│  (Service 2)     │
└──────────────────┘
    │
    ▼
┌──────────────────┐
│  Foundry Import  │  ──> walls → scene
│  (Service 3)     │
└──────────────────┘
    │
    ▼
Scene with Walls!
```

## Services

### Coordinator Service (Port 8000)

Main orchestrator that:
- Accepts prompts from the Foundry module
- Spawns agents for each pipeline stage
- Coordinates sequential processing
- Returns results

**Endpoints:**
- `POST /pipeline` - Full pipeline from prompt to walls
- `POST /generate-image` - Image generation only
- `POST /detect-edges` - Edge detection only
- `POST /import-foundry` - Foundry import only
- `GET /health` - Health check
- `GET /agents` - List active agents

### Image Generation Service (Port 8001)

Generates images from prompts using:
- **Stub Mode**: Placeholder images (default, no API key needed)
- **OpenAI DALL-E**: Real DALL-E 3 images
- **Stability AI**: Real Stable Diffusion images

### Edge Detection Service (Port 8002)

Processes images to extract wall coordinates using:
- Canny edge detection
- Sobel operator
- Line grouping algorithm

### Foundry Gateway (Port 8003)

Imports wall data into Foundry VTT scenes:
- Creates scenes if needed
- Adds wall objects to scene
- Handles Foundry API authentication

## Configuration

### Environment Variables

Create a `.env` file:

```bash
# Coordinator
LOG_LEVEL=INFO
MAX_AGENTS=10

# Image Generation
MODEL_NAME=stabilityai/stable-diffusion-xl-base-1.0
IMAGE_GEN_API_KEY=your_openai_or_stability_key_here

# Foundry
FOUNDRY_API_KEY=your_foundry_api_key_here
```

### Docker Compose Customization

Edit `docker-compose.yml` to:
- Change port mappings
- Add more services
- Configure resource limits

## Development

### Running Services Individually

```bash
# Coordinator
cd coordinator
python app.py

# Image Generation
cd services/image-gen
python app.py

# Edge Detection
cd services/edge-detection
python app.py

# Foundry Gateway
cd services/foundry-gateway
python app.py
```

### Testing with Stub Mode

The system works in "stub mode" by default, which:
- Generates placeholder images
- Creates synthetic wall data
- Doesn't require API keys
- Perfect for testing and development

### Build Images

```bash
docker-compose build
```

## API Documentation

### Generate Scene (Full Pipeline)

```bash
curl -X POST http://localhost:8000/pipeline \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "A futuristic city with tall buildings",
    "scene_id": "scene-123",
    "model": "stub"
  }'
```

Response:
```json
{
  "status": "success",
  "task_id": "uuid",
  "scene_id": "scene-123",
  "image_url": "/stub_images/image.png",
  "wall_count": 15,
  "walls": [...]
}
```

## Troubleshooting

### Services not starting
```bash
# Check Docker is running
docker info

# Rebuild and start
docker-compose down
docker-compose up --build
```

### Connection refused
- Verify all services are on the same Docker network
- Check service names in docker-compose.yml
- Verify coordinator can reach other services

### Foundry API errors
- Ensure Foundry is running
- Check API key permissions
- Verify network connectivity

## License

MIT License - See LICENSE file for details

## Contributing

Contributions welcome! Please see CONTRIBUTING.md for details.

## Acknowledgments

- Foundry VTT team for the amazing platform
- OpenHands team for the agent architecture
- AI model providers (OpenAI, Stability AI)
