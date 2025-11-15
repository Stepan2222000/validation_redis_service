"""
Logger utility for components.
Provides unified interface for logging to console and file.
"""

import logging
import os
from typing import Optional


# Log formatting
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# Path to log file (created in project root)
LOG_FILE = "application.log"

# Dictionary to store created loggers (to avoid duplicates)
_loggers = {}


def get_logger(name: str) -> logging.Logger:
    """
    Get logger for component.
    
    Args:
        name: Logger name (usually module __name__)
        
    Returns:
        Configured logger instance
    """
    # Return existing logger if already created
    if name in _loggers:
        return _loggers[name]
    
    # Create new logger
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)  # Minimum level - INFO
    
    # Check if handlers already exist (to avoid duplicates)
    if not logger.handlers:
        # Create formatter
        formatter = logging.Formatter(LOG_FORMAT, DATE_FORMAT)
        
        # Console handler
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)
        
        # File handler
        try:
            file_handler = logging.FileHandler(LOG_FILE, encoding='utf-8')
            file_handler.setLevel(logging.INFO)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        except Exception as e:
            # Log to console if file handler creation failed
            logger.error(f"Failed to create log file {LOG_FILE}: {e}")
    
    # Disable propagation to parent loggers
    logger.propagate = False
    
    # Save logger to dictionary
    _loggers[name] = logger
    
    return logger


def set_log_level(level: str) -> None:
    """
    Set logging level for all loggers.
    
    Args:
        level: Logging level (INFO, WARNING, ERROR, CRITICAL)
    """
    numeric_level = getattr(logging, level.upper(), None)
    if not isinstance(numeric_level, int):
        raise ValueError(f'Invalid log level: {level}')
    
    # Update level for all existing loggers
    for logger in _loggers.values():
        logger.setLevel(numeric_level)
        for handler in logger.handlers:
            handler.setLevel(numeric_level)


def clear_log_file() -> None:
    """
    Clear log file.
    """
    try:
        if os.path.exists(LOG_FILE):
            open(LOG_FILE, 'w').close()
    except Exception as e:
        # Use print since logger might not be initialized
        print(f"Failed to clear log file: {e}")