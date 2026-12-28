#!/usr/bin/env python3
"""
Image Generation Service

Generates images from prompts using various AI models.
Supports OpenAI DALL-E, Stability AI, and stub mode for testing.
"""

import os
import logging
import requests
import base64
from flask import Flask, request, jsonify
from datetime import datetime
import uuid

# Configure logging
logging.basicConfig(
    level=os.getenv('LOG_LEVEL', 'INFO'),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('image-gen')

app = Flask(__name__)

# Configuration
MODEL_NAME = os.getenv('MODEL_NAME', 'dalle-3')
MODE = os.getenv('MODE', 'stub')  # stub, openai, stability, comfyui
API_KEY = os.getenv('API_KEY', '')
COMFYUI_URL = os.getenv('COMFYUI_URL', 'http://localhost:8188')

# Stub directory for testing
STUB_DIR = '/app/stub_images'
os.makedirs(STUB_DIR, exist_ok=True)


def generate_with_stub(prompt, scene_id):
    """Generate a stub image (placeholder for testing)."""
    import random
    
    # Create a deterministic "image" based on prompt
    seed = hash(prompt) % 1000000
    
    image_path = f"{STUB_DIR}/{scene_id}_{uuid.uuid4().hex[:8]}.png"
    
    # Create a simple placeholder PNG using PIL
    try:
        from PIL import Image, ImageDraw
        
        # Create a colorful placeholder
        img = Image.new('RGB', (1024, 576), color=(seed % 255, (seed * 3) % 255, (seed * 7) % 255))
        draw = ImageDraw.Draw(img)
        
        # Add some pattern
        for i in range(0, 1024, 50):
            draw.line([(i, 0), (i, 576)], fill=(255, 255, 255), width=2)
        
        img.save(image_path, 'PNG')
        
        return {
            'image_url': f'/stub_images/{os.path.basename(image_path)}',
            'image_path': image_path,
            'model': 'stub',
            'timestamp': datetime.now().isoformat()
        }
    
    except Exception as e:
        logger.warning(f"Could not create PIL image: {str(e)}")
        # Fallback - just return a path
        with open(image_path, 'w') as f:
            f.write(f"STUB_IMAGE:{prompt}")
        
        return {
            'image_url': f'/stub_images/{os.path.basename(image_path)}',
            'image_path': image_path,
            'model': 'stub',
            'timestamp': datetime.now().isoformat()
        }


def generate_with_openai(prompt, scene_id):
    """Generate image using OpenAI DALL-E."""
    try:
        from openai import OpenAI
        
        client = OpenAI(api_key=API_KEY)
        
        response = client.images.generate(
            model=MODEL_NAME,
            prompt=prompt,
            size="1024x1024",
            quality="standard",
            n=1
        )
        
        image_url = response.data[0].url
        
        return {
            'image_url': image_url,
            'model': MODEL_NAME,
            'timestamp': datetime.now().isoformat()
        }
    
    except Exception as e:
        logger.error(f"OpenAI generation error: {str(e)}")
        raise


def generate_with_stability(prompt, scene_id):
    """Generate image using Stability AI."""
    try:
        response = requests.post(
            'https://api.stability.ai/v1/generation/stable-diffusion-xl-1024-v1-0/text-to-image',
            headers={
                'Authorization': f'Bearer {API_KEY}',
                'Content-Type': 'application/json',
            },
            json={
                'prompt': prompt,
                'cfg_scale': 7,
                'height': 576,
                'width': 1024,
                'samples': 1,
                'steps': 30
            },
            timeout=60
        )
        
        if response.status_code != 200:
            raise Exception(f"Stability API error: {response.text}")
        
        data = response.json()
        image_base64 = data['artifacts'][0]['base64']
        
        # Decode and save
        image_data = base64.b64decode(image_base64)
        image_path = f"{STUB_DIR}/{scene_id}_{uuid.uuid4().hex[:8]}.png"
        
        with open(image_path, 'wb') as f:
            f.write(image_data)
        
        return {
            'image_url': f'/stub_images/{os.path.basename(image_path)}',
            'image_path': image_path,
            'model': MODEL_NAME,
            'timestamp': datetime.now().isoformat()
        }
    
    except Exception as e:
        logger.error(f"Stability generation error: {str(e)}")
        raise


def generate_with_comfyui(prompt, scene_id):
    """Generate image using ComfyUI local instance."""
    try:
        # Submit workflow to ComfyUI
        workflow = {
            "prompt": prompt,
            "width": 1024,
            "height": 576,
            "steps": 30,
            "cfg_scale": 7.0
        }
        
        response = requests.post(
            f"{COMFYUI_URL}/generate",
            json=workflow,
            timeout=120
        )
        
        if response.status_code != 200:
            raise Exception(f"ComfyUI API error: {response.text}")
        
        result = response.json()
        image_url = result.get('image_url', result.get('image_path'))
        
        return {
            'image_url': image_url,
            'model': 'ComfyUI',
            'timestamp': datetime.now().isoformat()
        }
    
    except Exception as e:
        logger.error(f"ComfyUI generation error: {str(e)}")
        raise


@app.route('/generate', methods=['POST'])
def generate():
    """Generate an image from a prompt."""
    data = request.get_json()
    
    if not data or 'prompt' not in data:
        return jsonify({'error': 'Prompt is required'}), 400
    
    prompt = data['prompt']
    scene_id = data.get('scene_id', str(uuid.uuid4()))
    
    logger.info(f"Generating image for scene {scene_id}: {prompt[:50]}...")
    
    try:
        if MODE == 'stub':
            result = generate_with_stub(prompt, scene_id)
        elif MODE == 'openai':
            if not API_KEY:
                return jsonify({'error': 'API key required for OpenAI mode'}), 400
            result = generate_with_openai(prompt, scene_id)
        elif MODE == 'stability':
            if not API_KEY:
                return jsonify({'error': 'API key required for Stability mode'}), 400
            result = generate_with_stability(prompt, scene_id)
        elif MODE == 'comfyui':
            result = generate_with_comfyui(prompt, scene_id)
        else:
            return jsonify({'error': f'Unknown mode: {MODE}'}), 400
        
        return jsonify(result)
    
    except Exception as e:
        logger.error(f"Generation error: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/stub_images/<filename>', methods=['GET'])
def serve_stub_image(filename):
    """Serve stub images for testing."""
    return send_from_directory(STUB_DIR, filename)


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return jsonify({
        'status': 'healthy',
        'mode': MODE,
        'model': MODEL_NAME,
        'timestamp': datetime.now().isoformat()
    })


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8002, debug=True)
