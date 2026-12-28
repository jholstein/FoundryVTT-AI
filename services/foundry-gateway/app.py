#!/usr/bin/env python3
"""
Foundry VTT API Gateway

Imports wall data into Foundry VTT scenes via the Foundry API.
"""

import os
import logging
import requests
from flask import Flask, request, jsonify
from datetime import datetime
import uuid

# Configure logging
logging.basicConfig(
    level=os.getenv('LOG_LEVEL', 'INFO'),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('foundry-gateway')

app = Flask(__name__)

# Configuration
FOUNDRY_URL = os.getenv('FOUNDRY_URL', 'http://foundry:3000')
API_KEY = os.getenv('API_KEY', '')


def create_wall_object(wall_coords, scene_id, wall_id):
    """
    Create a Foundry VTT wall object from coordinates.
    
    Wall format for Foundry VTT:
    {
      _id: unique_id,
      scene: scene_id,
      c: [x1, y1, x2, y2],  // Coordinates
      dir: 0,               // Direction (0 = no light)
      light: 0,             // Light emission
      move: 0,              // Movement cost
      sense: 0,             // Sensing type
      testing: false,
      locked: false
    }
    """
    # wall_coords is a list of [x, y] points
    # Foundry walls need at least 2 points (line segment)
    
    walls = []
    
    for i in range(len(wall_coords) - 1):
        p1 = wall_coords[i]
        p2 = wall_coords[i + 1]
        
        wall = {
            '_id': f'wall-{wall_id}-{i}',
            'scene': scene_id,
            'c': [p1['x'], p1['y'], p2['x'], p2['y']],
            'dir': 0,
            'light': 0,
            'move': 0,
            'sense': 0,
            'testing': False,
            'locked': False
        }
        walls.append(wall)
    
    return walls


def import_to_foundry(scene_id, walls, original_image=None, grid_size=None, grid_type=None):
    """Import walls into a Foundry VTT scene."""
    try:
        # Get the scene from Foundry
        scene_response = requests.get(
            f"{FOUNDRY_URL}/api/scenes/{scene_id}",
            headers={'Authorization': f'Bearer {API_KEY}'},
            timeout=30
        )
        
        if scene_response.status_code == 404:
            # Scene doesn't exist, create it with background and walls
            logger.info(f"Scene {scene_id} not found, creating with background and walls...")
            return create_scene_with_walls(scene_id, original_image, walls, grid_size, grid_type)
        
        # Scene exists, just add walls
        # Get existing walls in the scene
        walls_response = requests.get(
            f"{FOUNDRY_URL}/api/scenes/{scene_id}/walls",
            headers={'Authorization': f'Bearer {API_KEY}'},
            timeout=30
        )
        
        existing_walls = walls_response.json().get('walls', []) if walls_response.status_code == 200 else []
        
        # Create new wall objects
        new_walls = []
        for i, wall_coords in enumerate(walls):
            wall_objects = create_wall_object(wall_coords, scene_id, i)
            new_walls.extend(wall_objects)
        
        all_walls = existing_walls + new_walls
        
        # Update the scene with walls
        update_response = requests.patch(
            f"{FOUNDRY_URL}/api/scenes/{scene_id}",
            headers={'Authorization': f'Bearer {API_KEY}'},
            json={'walls': all_walls},
            timeout=30
        )
        
        if update_response.status_code != 200:
            logger.error(f"Failed to update scene walls: {update_response.text}")
            return {'error': 'Failed to update scene walls'}
        
        return {
            'status': 'success',
            'scene_id': scene_id,
            'wall_count': len(new_walls),
            'total_walls': len(all_walls),
            'timestamp': datetime.now().isoformat()
        }
    
    except Exception as e:
        logger.error(f"Foundry import error: {str(e)}")
        raise


def create_scene_with_walls(scene_id, background_url, walls, grid_size=50, grid_type=1):
    """Create a new scene with background image and walls."""
    try:
        scene_data = {
            'name': f'AI-Generated Scene {scene_id[:8]}',
            'background': background_url or '',
            'grid': grid_size,
            'gridType': grid_type,
            'gridDistance': 5,
            'gridUnits': 'ft',
            'padding': 1,
            'gridScale': 1,
            'wallHeight': 20,
            'darkness': 0,
            'palette': '#000000',
            'ambientLight': {'x': 0, 'y': 0, 'color': '#ffffff', 'angle': 360, 'distance': 0, 'dim': 0, 'saturation': 0, 'shadows': 0},
            'lightingThreshold': 0.5,
            'fogColor': '#000000',
            'fogDensity': 0.5,
            'fogLimit': 0,
            'fogThreshold': 0,
            'walls': [],
            'tokens': [],
            'drawings': [],
            'notes': [],
            'templates': []
        }
        
        create_response = requests.post(
            f"{FOUNDRY_URL}/api/scenes",
            headers={'Authorization': f'Bearer {API_KEY}'},
            json=scene_data,
            timeout=60
        )
        
        if create_response.status_code != 200:
            logger.error(f"Failed to create scene: {create_response.text}")
            raise Exception(f"Failed to create scene: {create_response.text}")
        
        scene = create_response.json()
        created_scene_id = scene.get('_id', scene_id)
        
        logger.info(f"Created scene: {created_scene_id} with background")
        
        # Add walls to the scene
        wall_objects = []
        for i, wall_coords in enumerate(walls):
            wall_objects.extend(create_wall_object(wall_coords, created_scene_id, i))
        
        # Update scene with walls
        update_response = requests.patch(
            f"{FOUNDRY_URL}/api/scenes/{created_scene_id}",
            headers={'Authorization': f'Bearer {API_KEY}'},
            json={'walls': wall_objects},
            timeout=60
        )
        
        if update_response.status_code != 200:
            logger.error(f"Failed to add walls: {update_response.text}")
            raise Exception(f"Failed to add walls: {update_response.text}")
        
        return {
            'status': 'success',
            'scene_id': created_scene_id,
            'background_url': background_url,
            'wall_count': len(wall_objects),
            'timestamp': datetime.now().isoformat()
        }
    
    except Exception as e:
        logger.error(f"Scene creation error: {str(e)}")
        raise


@app.route('/import', methods=['POST'])
def import_walls():
    """Import wall data into Foundry VTT."""
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'Request body is required'}), 400
    
    scene_id = data.get('scene_id')
    walls = data.get('walls', [])
    
    if not scene_id:
        return jsonify({'error': 'Scene ID is required'}), 400
    
    logger.info(f"Importing {len(walls)} wall segments to scene {scene_id}")
    
    try:
        result = import_to_foundry(scene_id, walls, data.get('original_image'))
        return jsonify(result)
    
    except Exception as e:
        logger.error(f"Import error: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/create-scene', methods=['POST'])
def create_scene():
    """Create a new scene with background and walls."""
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'Request body is required'}), 400
    
    scene_id = data.get('scene_id')
    scene_name = data.get('scene_name', f'AI-Generated Scene {datetime.now().strftime("%Y-%m-%d %H:%M")}')
    background_url = data.get('background_url')
    walls = data.get('walls', [])
    grid_size = data.get('grid_size', 50)
    grid_type = data.get('grid_type', 1)  # 1=square, 2=horizontal hex, 3=vertical hex, 4=isometric
    
    if not scene_id:
        return jsonify({'error': 'Scene ID is required'}), 400
    
    logger.info(f"Creating scene {scene_id} with background and {len(walls)} walls")
    
    try:
        result = create_scene_with_walls(scene_id, background_url, walls, grid_size, grid_type)
        return jsonify(result)
    
    except Exception as e:
        logger.error(f"Scene creation error: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return jsonify({
        'status': 'healthy',
        'foundry_url': FOUNDRY_URL,
        'timestamp': datetime.now().isoformat()
    })


@app.route('/scenes', methods=['GET'])
def list_scenes():
    """List scenes in Foundry."""
    try:
        response = requests.get(
            f"{FOUNDRY_URL}/api/scenes",
            headers={'Authorization': f'Bearer {API_KEY}'},
            timeout=30
        )
        
        if response.status_code == 200:
            return jsonify(response.json())
        else:
            return jsonify({'error': 'Failed to fetch scenes'}), response.status_code
    
    except Exception as e:
        logger.error(f"Error listing scenes: {str(e)}")
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8004, debug=True)
