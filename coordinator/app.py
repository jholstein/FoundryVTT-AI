#!/usr/bin/env python3
"""
Foundry VTT AI Coordinator/Hypervisor

Orchestrates AI pipeline for generating scenes from prompts:
1. Image Generation (prompt → image)
2. Edge Detection (image → wall coordinates)
3. Foundry Import (walls → scene)

Uses agent spawning to handle each task sequentially.
"""

import os
import requests
import logging
from flask import Flask, request, jsonify, send_from_directory
from datetime import datetime
import uuid

# Configure logging
logging.basicConfig(
    level=os.getenv('LOG_LEVEL', 'INFO'),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('coordinator')

app = Flask(__name__)

# Service URLs from environment
IMAGE_GEN_URL = os.getenv('IMAGE_GEN_URL', 'http://image-gen:8001')
EDGE_DETECTION_URL = os.getenv('EDGE_DETECTION_URL', 'http://edge-detection:8002')
FOUNDRY_API_URL = os.getenv('FOUNDRY_API_URL', 'http://foundry-gateway:8003')


class AgentPool:
    """Manages agent instances for concurrent task processing."""
    
    def __init__(self):
        self.agents = {}
        self.max_agents = int(os.getenv('MAX_AGENTS', '10'))
    
    def spawn_agent(self, task_type, task_id):
        """Spawn a new agent for a specific task."""
        if len(self.agents) >= self.max_agents:
            raise Exception("Maximum agents reached")
        
        agent_id = f"{task_type}-{task_id}-{uuid.uuid4().hex[:8]}"
        self.agents[agent_id] = {
            'task_id': task_id,
            'task_type': task_type,
            'status': 'spawned',
            'created_at': datetime.now().isoformat()
        }
        logger.info(f"Spawned agent {agent_id} for task {task_id}")
        return agent_id
    
    def get_agent(self, agent_id):
        return self.agents.get(agent_id)
    
    def update_agent_status(self, agent_id, status):
        if agent_id in self.agents:
            self.agents[agent_id]['status'] = status
            self.agents[agent_id]['updated_at'] = datetime.now().isoformat()
    
    def cleanup_agent(self, agent_id):
        if agent_id in self.agents:
            del self.agents[agent_id]


agent_pool = AgentPool()


def process_with_agent(task_type, task_id, data):
    """Process a task using an agent from the pool."""
    agent_id = agent_pool.spawn_agent(task_type, task_id)
    
    try:
        # Simulate agent processing with service calls
        result = None
        
        if task_type == 'image-gen':
            response = requests.post(
                f"{IMAGE_GEN_URL}/generate",
                json=data,
                timeout=120
            )
            result = response.json()
        
        elif task_type == 'edge-detection':
            response = requests.post(
                f"{EDGE_DETECTION_URL}/detect",
                json=data,
                timeout=60
            )
            result = response.json()
        
        elif task_type == 'foundry-create-scene':
            response = requests.post(
                f"{FOUNDRY_API_URL}/create-scene",
                json=data,
                timeout=60
            )
            result = response.json()
        
        elif task_type == 'foundry-import':
            response = requests.post(
                f"{FOUNDRY_API_URL}/import",
                json=data,
                timeout=60
            )
            result = response.json()
        
        agent_pool.update_agent_status(agent_id, 'completed')
        return result
    
    except Exception as e:
        agent_pool.update_agent_status(agent_id, 'failed')
        logger.error(f"Agent {agent_id} failed: {str(e)}")
        raise
    
    finally:
        agent_pool.cleanup_agent(agent_id)


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'active_agents': len(agent_pool.agents)
    })


@app.route('/pipeline', methods=['POST'])
def pipeline():
    """
    Main pipeline endpoint.
    Processes a prompt through the full AI workflow.
    Creates a scene with image background and walls.
    """
    data = request.get_json()
    
    if not data or 'prompt' not in data:
        return jsonify({'error': 'Prompt is required'}), 400
    
    prompt = data['prompt']
    scene_id = data.get('scene_id', str(uuid.uuid4()))
    scene_name = data.get('scene_name', f'AI-Generated Scene {datetime.now().strftime("%Y-%m-%d %H:%M")}')
    grid_size = data.get('grid_size', 50)
    grid_type = data.get('grid_type', 1)  # 1=square, 2=horizontal hex, 3=vertical hex, 4=isometric
    options = data.get('options', {})
    
    task_id = str(uuid.uuid4())
    logger.info(f"Starting pipeline for task {task_id} with prompt: {prompt[:50]}...")
    
    try:
        # Step 1: Image Generation
        logger.info(f"Agent 1/4: Image generation")
        image_result = process_with_agent(
            'image-gen',
            task_id,
            {'prompt': prompt, 'scene_id': scene_id, 'grid_size': grid_size, 'grid_type': grid_type, **options}
        )
        
        image_url = image_result.get('image_url')
        if not image_url:
            raise Exception("Image generation failed to return an image")
        
        logger.info(f"Generated image: {image_url}")
        
        # Step 2: Edge Detection
        logger.info(f"Agent 2/4: Edge detection")
        edge_result = process_with_agent(
            'edge-detection',
            task_id,
            {'image_url': image_url, 'scene_id': scene_id}
        )
        
        wall_coordinates = edge_result.get('walls', [])
        logger.info(f"Detected {len(wall_coordinates)} walls")
        
        # Step 3: Create Foundry scene with image + walls
        logger.info(f"Agent 3/4: Create scene with background and walls")
        scene_result = process_with_agent(
            'foundry-create-scene',
            task_id,
            {
                'scene_id': scene_id,
                'scene_name': scene_name,
                'background_url': image_url,
                'walls': wall_coordinates,
                'grid_size': grid_size,
                'grid_type': grid_type
            }
        )
        
        # Step 4: Import additional wall data
        logger.info(f"Agent 4/4: Import walls to scene")
        import_result = process_with_agent(
            'foundry-import',
            task_id,
            {
                'scene_id': scene_id,
                'walls': wall_coordinates,
                'original_image': image_url
            }
        )
        
        return jsonify({
            'status': 'success',
            'task_id': task_id,
            'scene_id': scene_id,
            'scene_name': scene_name,
            'prompt': prompt,
            'image_url': image_url,
            'wall_count': len(wall_coordinates),
            **scene_result,
            **import_result
        })
    
    except requests.exceptions.RequestException as e:
        logger.error(f"Service communication error: {str(e)}")
        return jsonify({'error': f'Service error: {str(e)}'}), 503
    
    except Exception as e:
        logger.error(f"Pipeline error: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/generate-image', methods=['POST'])
def generate_image():
    """Direct image generation endpoint."""
    data = request.get_json()
    
    if not data or 'prompt' not in data:
        return jsonify({'error': 'Prompt is required'}), 400
    
    result = process_with_agent('image-gen', str(uuid.uuid4()), data)
    return jsonify(result)


@app.route('/detect-edges', methods=['POST'])
def detect_edges():
    """Direct edge detection endpoint."""
    data = request.get_json()
    
    if not data or 'image_url' not in data:
        return jsonify({'error': 'Image URL is required'}), 400
    
    result = process_with_agent('edge-detection', str(uuid.uuid4()), data)
    return jsonify(result)


@app.route('/import-foundry', methods=['POST'])
def import_foundry():
    """Direct Foundry import endpoint."""
    data = request.get_json()
    
    if not data or 'walls' not in data:
        return jsonify({'error': 'Walls data is required'}), 400
    
    result = process_with_agent('foundry-import', str(uuid.uuid4()), data)
    return jsonify(result)


@app.route('/agents', methods=['GET'])
def list_agents():
    """List active agents."""
    return jsonify({
        'agents': agent_pool.agents,
        'count': len(agent_pool.agents)
    })


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8001, debug=True)
