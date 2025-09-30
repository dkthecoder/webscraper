import yaml
import os
from pathlib import Path
from typing import Dict, Any, List
import logging

logger = logging.getLogger(__name__)

class ConfigLoader:
    def __init__(self, config_dir: str = "config/"):
        self.config_dir = Path(config_dir)
        self.config_cache = {}

    def load_all_configs(self) -> Dict[str, Any]:
        """Load all configuration files and merge them into a single config dictionary"""
        try:
            config = {}

            # Load the three main config files directly
            searches = self.load_yaml_file("searches.yaml")
            config.update(searches)

            system_settings = self.load_yaml_file("system_settings.yaml")
            config.update(system_settings)

            email_config = self.load_yaml_file("email_patterns.yaml")
            config['email_patterns'] = email_config

            # Validate configuration
            self._validate_config(config)

            logger.info(f"Successfully loaded configuration from {self.config_dir}")
            return config

        except Exception as e:
            logger.error(f"Failed to load configuration: {e}")
            raise

    def _merge_configs(self, base_config: Dict[str, Any], overrides: Dict[str, Any]) -> Dict[str, Any]:
        """Merge override configuration into base configuration"""
        import copy
        merged = copy.deepcopy(base_config)

        def merge_dict(base, override):
            for key, value in override.items():
                if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                    merge_dict(base[key], value)
                else:
                    base[key] = value

        merge_dict(merged, overrides)
        return merged

    def load_yaml_file(self, filename: str) -> Dict[str, Any]:
        """Load a specific YAML configuration file"""
        file_path = self.config_dir / filename

        if not file_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {file_path}")

        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                config = yaml.safe_load(file)
                self.config_cache[filename] = config
                logger.debug(f"Loaded config file: {filename}")
                return config
        except yaml.YAMLError as e:
            logger.error(f"Error parsing YAML file {filename}: {e}")
            raise
        except Exception as e:
            logger.error(f"Error reading config file {filename}: {e}")
            raise

    def get_active_searches(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Get list of search targets that are marked as active"""
        search_targets = config.get('search_targets', [])
        active_searches = [target for target in search_targets if target.get('activate', False)]

        logger.info(f"Found {len(active_searches)} active searches out of {len(search_targets)} total")
        return active_searches

    def get_global_settings(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Get global settings with defaults"""
        defaults = {
            'max_results_per_search': 500,
            'exclude_chains': True,
            'min_rating': 3.0,
            'require_website': False,
            'min_email_confidence': 0.6,
            'run_parallel': False,
            'max_concurrent': 2,
            'enable_proxy_rotation': False
        }

        global_settings = config.get('global_settings', {})

        # Merge with defaults
        for key, default_value in defaults.items():
            if key not in global_settings:
                global_settings[key] = default_value

        return global_settings

    def get_rate_limiting_config(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Get rate limiting configuration with defaults"""
        global_settings = config.get('global_settings', {})
        rate_limiting = global_settings.get('rate_limiting', {})

        defaults = {
            'google_maps_delay': 2.0,
            'website_crawl_delay': 1.5,
            'social_media_delay': 3.0,
            'auto_adjust': True,
            'max_delay': 10.0
        }

        for key, default_value in defaults.items():
            if key not in rate_limiting:
                rate_limiting[key] = default_value

        return rate_limiting

    def get_csv_output_config(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Get CSV output configuration with defaults"""
        csv_config = config.get('csv_output', {})

        defaults = {
            'default_format': 'instantly',
            'auto_export': True,
            'combine_all_searches': False,
            'output_directory': 'data/exports/'
        }

        for key, default_value in defaults.items():
            if key not in csv_config:
                csv_config[key] = default_value

        return csv_config

    def get_logging_config(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Get logging configuration with defaults"""
        global_settings = config.get('global_settings', {})
        logging_config = global_settings.get('logging', {})

        defaults = {
            'show_progress': True,
            'log_to_file': True,
            'log_file_path': 'data/logs/scraper.log',
            'console_level': 'INFO',
            'file_level': 'DEBUG'
        }

        for key, default_value in defaults.items():
            if key not in logging_config:
                logging_config[key] = default_value

        return logging_config

    def _validate_config(self, config: Dict[str, Any]) -> None:
        """Validate the configuration for required fields and correct structure"""
        required_top_level = ['search_targets', 'global_settings', 'csv_output']

        for field in required_top_level:
            if field not in config:
                raise ValueError(f"Missing required configuration section: {field}")

        # Validate search targets
        search_targets = config.get('search_targets', [])
        if not isinstance(search_targets, list):
            raise ValueError("search_targets must be a list")

        for i, target in enumerate(search_targets):
            required_fields = ['name', 'country', 'city', 'keywords', 'category']
            for field in required_fields:
                if field not in target:
                    raise ValueError(f"Search target {i} missing required field: {field}")

        # Validate global settings structure
        global_settings = config.get('global_settings', {})
        if not isinstance(global_settings, dict):
            raise ValueError("global_settings must be a dictionary")

        logger.debug("Configuration validation passed")

    def save_config(self, config: Dict[str, Any], filename: str) -> None:
        """Save configuration back to YAML file"""
        file_path = self.config_dir / filename

        try:
            with open(file_path, 'w', encoding='utf-8') as file:
                yaml.dump(config, file, default_flow_style=False, indent=2)
            logger.info(f"Saved configuration to {filename}")
        except Exception as e:
            logger.error(f"Failed to save configuration to {filename}: {e}")
            raise

    def update_search_target_status(self, search_name: str, activate: bool) -> None:
        """Update the activate status of a specific search target"""
        try:
            config = self.load_yaml_file("search_criteria.yaml")

            for target in config.get('search_targets', []):
                if target.get('name') == search_name:
                    target['activate'] = activate
                    break
            else:
                raise ValueError(f"Search target '{search_name}' not found")

            self.save_config(config, "search_criteria.yaml")
            logger.info(f"Updated search target '{search_name}' activate status to {activate}")

        except Exception as e:
            logger.error(f"Failed to update search target status: {e}")
            raise