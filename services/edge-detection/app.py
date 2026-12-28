#!/usr/bin/env python3
"""
Edge Detection Service

Processes images to detect edges and generate wall coordinates
for Foundry VTT scenes.
"""

import os
import logging
import requests
import io
import base64
import numpy as np
import cv2
from flask import Flask, request, jsonify, send_from_directory
from datetime import datetime
from PIL import Image
import uuid

# Configure logging
logging.basicConfig(
    level=os.getenv('LOG_LEVEL', 'INFO'),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('edge-detection')

app = Flask(__name__)

# Configuration
OUTPUT_DIR = '/app/output'
os.makedirs(OUTPUT_DIR, exist_ok=True)


def download_image(image_url_or_path):
    """Download or load an image from URL or local path."""
    try:
        if image_url_or_path.startswith(('http://', 'https://')):
            response = requests.get(image_url_or_path, timeout=30)
            response.raise_for_status()
            return Image.open(io.BytesIO(response.content))
        else:
            return Image.open(image_url_or_path)
    except Exception as e:
        logger.error(f"Error downloading image: {str(e)}")
        raise


def detect_edges_canny(image, threshold1=100, threshold2=200):
    """Detect edges using Canny edge detection."""
    # Convert to numpy array
    img_array = np.array(image)
    
    # Convert to grayscale
    gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
    
    # Apply Gaussian blur
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    
    # Canny edge detection
    edges = cv2.Canny(blurred, threshold1, threshold2)
    
    return edges


def detect_edges_sobel(image):
    """Detect edges using Sobel operator."""
    img_array = np.array(image)
    gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
    
    # Sobel in x and y directions
    sobel_x = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
    sobel_y = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
    
    # Combine
    sobel_combined = cv2.magnitude(sobel_x, sobel_y)
    sobel_normalized = cv2.normalize(sobel_combined, None, 0, 255, cv2.NORM_MINMAX)
    
    return sobel_normalized.astype(np.uint8)


def edges_to_walls(edges, image_width, image_height, threshold=50):
    """
    Convert edge map to wall coordinates for Foundry VTT.
    
    Walls are represented as line segments with x1, y1, x2, y2 coordinates.
    Coordinates are normalized to 0-1000 range for Foundry VTT.
    """
    walls = []
    
    # Find edge points
    edge_points = np.column_stack(np.where(edges > threshold))
    
    if len(edge_points) == 0:
        return walls
    
    # Downsample for efficiency (Foundry doesn't need pixel-perfect walls)
    step = max(1, len(edge_points) // 5000)
    edge_points = edge_points[::step]
    
    # Convert to Foundry coordinate system (0-1000 range)
    scale_x = 1000 / image_width
    scale_y = 1000 / image_height
    
    # Group nearby points into line segments
    current_wall = []
    
    for y, x in edge_points:
        point = {
            'x': round(x * scale_x, 2),
            'y': round(y * scale_y, 2)
        }
        
        if len(current_wall) < 2:
            current_wall.append(point)
        else:
            # Check if this point continues the wall
            last_point = current_wall[-1]
            distance = np.sqrt((point['x'] - last_point['x'])**2 + (point['y'] - last_point['y'])**2)
            
            if distance < 50:  # Continue wall if close enough
                current_wall.append(point)
            else:
                # Start new wall
                if len(current_wall) >= 2:
                    walls.append(current_wall)
                current_wall = [point]
    
    # Don't forget the last wall
    if len(current_wall) >= 2:
        walls.append(current_wall)
    
    return walls


def process_image(image_url):
    """Process an image and return wall data."""
    logger.info(f"Processing image: {image_url}")
    
    try:
        # Download image
        response = requests.get(image_url, timeout=30)
        response.raise_for_status()
        
        image = Image.open(io.BytesIO(response.content))
        image_width, image_height = image.size
        
        logger.info(f"Image size: {image_width}x{image_height}")
        
        # Detect edges using Canny
        edges = detect_edges_canny(image)
        
        # Convert to walls
        walls = edges_to_walls(edges, image_width, image_height)
        
        logger.info(f"Generated {len(walls)} wall segments")
        
        # Save edge image for reference
        edge_image_path = f"{OUTPUT_DIR}/edges_{uuid.uuid4().hex[:8]}.png"
        cv2.imwrite(edge_image_path, edges)
        
        return {
            'walls': walls,
            'wall_count': len(walls),
            'edge_image_url': f'/output/edges_{os.path.basename(edge_image_path)}',
            'original_size': {'width': image_width, 'height': image_height},
            'timestamp': datetime.now().isoformat()
        }
    
    except Exception as e:
        logger.error(f"Edge detection error: {str(e)}")
        raise


# Import io at module level
import io


@app.route('/detect', methods=['POST'])
def detect():
    """Detect edges and return wall coordinates."""
    data = request.get_json()
    
    if not data or 'image_url' not in data:
        return jsonify({'error': 'Image URL is required'}), 400
    
    image_url = data['image_url']
    scene_id = data.get('scene_id', str(uuid.uuid4()))
    
    try:
        result = process_image(image_url)
        return jsonify(result)
    
    except Exception as e:
        logger.error(f"Detection error: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/output/<filename>', methods=['GET'])
def serve_output(filename):
    """Serve output files."""
    return send_from_directory(OUTPUT_DIR, filename)


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat()
    })


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8003, debug=True)
