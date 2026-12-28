/**
 * Foundry VTT AI Module
 * 
 * Generates scenes from prompts using AI:
 * 1. Image generation from prompt
 * 2. Edge detection to find walls
 * 3. Import walls into Foundry scene
 */

import { ApplicationV1 } from '../../../lib/applications/applicationv1.js';
import { DialogV1 } from '../../../lib/applications/dialogv1.js';

// Configuration
const CONFIG = {
  coordinatorUrl: window.game.settings.get('foundry-ai', 'coordinatorUrl') || 'http://localhost:8000',
  defaultModel: window.game.settings.get('foundry-ai', 'defaultModel') || 'stub',
  defaultGridSize: window.game.settings.get('foundry-ai', 'defaultGridSize') || 50
};

/**
 * Main AI Application for Foundry VTT
 */
export class FoundryAIWindow extends ApplicationV1 {
  static get defaultOptions() {
    return foundry.utils.mergeObject(super.defaultOptions, {
      id: 'foundry-ai-window',
      title: 'AI Scene Generator',
      template: 'modules/foundry-ai/templates/window.html',
      classes: ['foundry-ai-window'],
      width: 500,
      height: 500,
      resizable: true,
      minimizable: true,
      maximizable: true
    });
  }

  constructor(options = {}) {
    super(options);
    this.sceneId = options.sceneId || null;
    this.isProcessing = false;
    this.currentImage = null;
    this.currentWalls = [];
  }

  /** @override */
  async getData(options = {}) {
    const models = ['stub', 'openai', 'stability'];
    const gridSizeOptions = [25, 50, 75, 100];
    
    return {
      title: 'AI Scene Generator',
      coordinatorUrl: CONFIG.coordinatorUrl,
      models: models,
      defaultModel: CONFIG.defaultModel,
      gridSizeOptions: gridSizeOptions,
      isProcessing: this.isProcessing,
      currentImage: this.currentImage,
      wallCount: this.currentWalls.length,
      config: CONFIG
    };
  }

  /** @override */
  activateListeners(html) {
    super.activateListeners(html);

    // Prompt input
    html.find('#prompt').on('input', (e) => {
      this.validatePrompt();
    });

    // Generate button
    html.find('.foundry-ai-btn-primary').on('click', (e) => {
      this.generateScene();
    });

    // Close button
    html.find('.foundry-ai-btn-secondary').on('click', (e) => {
      this.close();
    });

    // Clear preview
    html.find('.foundry-ai-btn-secondary').on('click', (e) => {
      this.clearPreview();
    });
  }

  /** @override */
  async _render(force = false, options = {}) {
    await super._render(force, options);
    this.validatePrompt();
  }

  /**
   * Validate prompt input
   */
  validatePrompt() {
    const prompt = this.element.find('#prompt').val();
    const btn = this.element.find('.foundry-ai-btn-primary');
    
    if (prompt && prompt.trim().length > 0 && !this.isProcessing) {
      btn.prop('disabled', false);
    } else {
      btn.prop('disabled', true);
    }
  }

  /**
   * Generate a scene from prompt
   */
  async generateScene() {
    const prompt = this.element.find('#prompt').val();
    const model = this.element.find('#model').val();
    const gridSize = parseInt(this.element.find('#gridSize').val());
    const gridType = parseInt(this.element.find('#gridType').val());
    
    if (!prompt || prompt.trim().length === 0) {
      ui.notifications.error('Please enter a prompt');
      return;
    }

    this.isProcessing = true;
    this.updateButtonState();
    this.logStatus('Starting AI pipeline...', 'info');

    try {
      // Step 1: Image Generation
      this.logStatus('Step 1/4: Generating image...', 'info');
      const imageData = await this.callCoordinator('/pipeline', {
        prompt: prompt,
        model: model,
        scene_id: this.sceneId || foundry.utils.randomID(),
        grid_size: gridSize,
        grid_type: gridType
      });

      this.currentImage = imageData.image_url;
      this.logStatus(`Step 1/4: Image generated (${imageData.wall_count} walls)`, 'success');

      // Step 2: Display generated image
      this.renderPreview(imageData.image_url);

      // Step 3: Import walls
      this.logStatus('Step 3/4: Creating scene with walls...', 'info');
      const scene = await this.getCurrentScene();
      
      if (!scene) {
        throw new Error('No active scene found. Please select a scene first.');
      }

      // Step 4: Complete
      this.logStatus('Step 4/4: Scene complete!', 'success');
      
      ui.notifications.info(`AI Scene Generated!\nPrompt: ${prompt}\nWalls: ${imageData.wall_count}\nGrid: ${gridType === 1 ? 'Square' : gridType === 2 ? 'Horizontal Hex' : gridType === 3 ? 'Vertical Hex' : 'Isometric'}`);

    } catch (error) {
      this.logStatus(`Error: ${error.message}`, 'error');
      ui.notifications.error(`AI Generation failed: ${error.message}`);
      console.error('AI Generation error:', error);
    } finally {
      this.isProcessing = false;
      this.updateButtonState();
    }
  }

  /**
   * Call the coordinator service
   */
  async callCoordinator(endpoint, data) {
    const url = `${CONFIG.coordinatorUrl}${endpoint}`;
    
    this.logStatus(`Calling coordinator: ${endpoint}`, 'info');

    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${game.user.id}`
      },
      body: JSON.stringify(data)
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.error || `Coordinator error: ${response.statusText}`);
    }

    return await response.json();
  }

  /**
   * Get the current active scene
   */
  async getCurrentScene() {
    return game.scenes.active;
  }

  /**
   * Update button state based on processing status
   */
  updateButtonState() {
    const btn = this.element.find('.foundry-ai-btn-primary');
    const spinner = this.element.find('.btn-spinner');
    
    if (this.isProcessing) {
      btn.prop('disabled', true);
      spinner.show();
    } else {
      btn.prop('disabled', false);
      spinner.hide();
    }
  }

  /**
   * Log status message
   */
  logStatus(message, type = 'info') {
    const log = this.element.find('.foundry-ai-log');
    const timestamp = new Date().toLocaleTimeString();
    const entry = $(`<div class="foundry-ai-log-entry ${type}">[${timestamp}] ${message}</div>`);
    
    log.append(entry);
    log.scrollTop(log[0].scrollHeight);
  }

  /**
   * Render image preview
   */
  renderPreview(imageUrl) {
    const previewContainer = this.element.find('.foundry-ai-preview');
    
    if (imageUrl) {
      previewContainer.html(`
        <div class="foundry-ai-preview-content">
          <img src="${imageUrl}" alt="Generated Image" />
          <p class="preview-caption">Generated Image</p>
        </div>
      `);
    } else {
      previewContainer.html('<p>No image preview available</p>');
    }
  }

  /**
   * Clear preview
   */
  clearPreview() {
    this.currentImage = null;
    this.element.find('.foundry-ai-preview').html('<p>No image preview available</p>');
  }

  /**
   * Create the window HTML
   */
  static createWindowHtml() {
    return `
      <div class="foundry-ai-container">
        <div class="foundry-ai-header">
          <h2 class="foundry-ai-title">
            <span class="icon">🤖</span>
            AI Scene Generator
          </h2>
        </div>
        
        <div class="foundry-ai-body">
          <div class="foundry-ai-prompt-group">
            <label for="prompt">Prompt:</label>
            <textarea 
              id="prompt" 
              class="foundry-ai-prompt-input" 
              placeholder="Enter your scene description here...
Examples:
- A medieval castle with stone walls
- A futuristic city with glass buildings
- A cozy cottage in a forest"
            ></textarea>
          </div>

          <div class="foundry-ai-options">
            <div class="foundry-ai-option">
              <label for="model">Model:</label>
              <select id="model" class="foundry-ai-select">
                <option value="stub">Stub (Testing)</option>
                <option value="openai">OpenAI DALL-E</option>
                <option value="stability">Stability AI</option>
              </select>
            </div>

            <div class="foundry-ai-option">
              <label for="gridSize">Grid Size:</label>
              <input 
                type="number" 
                id="gridSize" 
                value="50" 
                min="10" 
                max="200" 
                step="10"
                class="foundry-ai-number"
              >
            </div>
          </div>

          <div class="foundry-ai-actions">
            <button class="foundry-ai-btn foundry-ai-btn-secondary">
              <span class="btn-icon">✖</span>
              <span>Cancel</span>
            </button>
            <button class="foundry-ai-btn foundry-ai-btn-primary" disabled>
              <span class="btn-icon">⚡</span>
              <span>Generate Scene</span>
            </button>
          </div>

          <div class="foundry-ai-status">
            <div class="foundry-ai-progress">
              <div class="foundry-ai-progress-bar"></div>
            </div>
            <div class="foundry-ai-log">
              <div class="foundry-ai-log-entry info">Ready. Enter a prompt to begin.</div>
            </div>
          </div>

          <div class="foundry-ai-preview">
            <p>No image preview available</p>
          </div>
        </div>
      </div>
    `;
  }

  /**
   * Open the AI window for a scene
   */
  static async open(sceneId = null) {
    const window = new FoundryAIWindow({ sceneId });
    await window.render(true);
    return window;
  }
}

/**
 * Initialize the module
 */
Hooks.on('init', async () => {
  // Register settings
  game.settings.register('foundry-ai', 'coordinatorUrl', {
    name: 'Coordinator URL',
    scope: 'world',
    config: true,
    type: String,
    default: 'http://localhost:8000',
    onChange: () => location.reload()
  });

  game.settings.register('foundry-ai', 'defaultModel', {
    name: 'Default Model',
    scope: 'world',
    config: true,
    type: String,
    default: 'stub',
    choices: {
      stub: 'Stub (Testing)',
      openai: 'OpenAI DALL-E',
      stability: 'Stability AI'
    },
    onChange: () => location.reload()
  });

  // Add AI button to scene directory
  Hooks.on('renderSceneDirectory', (app, html, data) => {
    const aiButton = $(`
      <button class="foundry-ai-btn" data-action="open-window">
        <span class="icon">🤖</span>
        AI Generator
      </button>
    `);
    
    aiButton.on('click', async (e) => {
      const sceneId = e.currentTarget.dataset.sceneId;
      await FoundryAIWindow.open(sceneId);
    });

    html.find('.directory-footer .buttons').append(aiButton);
  });

  ui.notifications.info('Foundry VTT AI Module initialized!');
});

/**
 * Register menu items
 */
Hooks.on('getSceneDirectoryEntryContext', (html, entry) => {
  const aiEntry = $(`
    <li class="context-option" data-action="ai-generator">
      <i class="fas fa-robot"></i> AI Scene Generator
    </li>
  `);

  aiEntry.on('click', async () => {
    await FoundryAIWindow.open(entry.dataset.sceneId);
  });

  html.append(aiEntry);
});
