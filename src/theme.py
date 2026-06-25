"""
Enterprise Theme System for AI Recruiter V4.1
Professional SaaS styling inspired by LinkedIn Recruiter, SeekOut, Ashby, Eightfold
"""
import streamlit as st
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)


class ThemeConfig:
    """Enterprise theme configuration with light, dark, compact, and executive modes."""
    
    # Color Palette - Professional Enterprise
    COLORS = {
        # Primary Colors
        "primary": "#0A66C2",  # LinkedIn Blue
        "primary_dark": "#004182",
        "primary_light": "#4A8BCA",
        
        # Secondary Colors
        "secondary": "#00A0DC",  # Light Blue
        "accent": "#FF7F50",  # Coral Orange
        
        # Neutral Colors
        "background": "#FFFFFF",
        "surface": "#F8F9FA",
        "surface_alt": "#E9ECEF",
        "border": "#DEE2E6",
        "border_light": "#E9ECEF",
        
        # Text Colors
        "text_primary": "#191919",
        "text_secondary": "#6B7280",
        "text_tertiary": "#9CA3AF",
        "text_inverse": "#FFFFFF",
        
        # Status Colors
        "success": "#10B981",
        "success_light": "#D1FAE5",
        "warning": "#F59E0B",
        "warning_light": "#FEF3C7",
        "error": "#EF4444",
        "error_light": "#FEE2E2",
        "info": "#3B82F6",
        "info_light": "#DBEAFE",
        
        # Score Colors
        "score_high": "#10B981",  # Green
        "score_medium": "#F59E0B",  # Yellow
        "score_low": "#EF4444",  # Red
    }
    
    # Typography
    FONTS = {
        "primary": "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        "heading": "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        "mono": "'JetBrains Mono', 'Fira Code', monospace",
    }
    
    FONT_SIZES = {
        "xs": "12px",
        "sm": "14px",
        "base": "16px",
        "lg": "18px",
        "xl": "20px",
        "2xl": "24px",
        "3xl": "30px",
        "4xl": "36px",
    }
    
    FONT_WEIGHTS = {
        "normal": "400",
        "medium": "500",
        "semibold": "600",
        "bold": "700",
    }
    
    # Spacing Scale
    SPACING = {
        "0": "0px",
        "1": "4px",
        "2": "8px",
        "3": "12px",
        "4": "16px",
        "5": "20px",
        "6": "24px",
        "8": "32px",
        "10": "40px",
        "12": "48px",
        "16": "64px",
        "20": "80px",
    }
    
    # Border Radius
    BORDER_RADIUS = {
        "sm": "4px",
        "md": "8px",
        "lg": "12px",
        "xl": "16px",
        "full": "9999px",
    }
    
    # Shadows
    SHADOWS = {
        "sm": "0 1px 2px 0 rgba(0, 0, 0, 0.05)",
        "md": "0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06)",
        "lg": "0 10px 15px -3px rgba(0, 0, 0, 0.1), 0 4px 6px -2px rgba(0, 0, 0, 0.05)",
        "xl": "0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 10px 10px -5px rgba(0, 0, 0, 0.04)",
        "2xl": "0 25px 50px -12px rgba(0, 0, 0, 0.25)",
    }
    
    # Transitions
    TRANSITIONS = {
        "fast": "150ms ease-in-out",
        "base": "200ms ease-in-out",
        "slow": "300ms ease-in-out",
    }
    
    # Z-Index Scale
    Z_INDEX = {
        "dropdown": 1000,
        "sticky": 1020,
        "fixed": 1030,
        "modal_backdrop": 1040,
        "modal": 1050,
        "popover": 1060,
        "tooltip": 1070,
    }


class DarkThemeConfig(ThemeConfig):
    """Dark mode theme configuration."""
    
    COLORS = {
        # Primary Colors
        "primary": "#3B82F6",
        "primary_dark": "#2563EB",
        "primary_light": "#60A5FA",
        
        # Secondary Colors
        "secondary": "#94A3B8",
        "accent": "#3B82F6",
        
        # Neutral Colors
        "background": "#0B1220",
        "surface": "#111827",
        "surface_alt": "#1F2937",
        "border": "#1F2937",
        "border_light": "#374151",
        
        # Text Colors
        "text_primary": "#FFFFFF",
        "text_secondary": "#94A3B8",
        "text_tertiary": "#CBD5E1",
        "text_inverse": "#0B1220",
        
        # Status Colors
        "success": "#10B981",
        "success_light": "#D1FAE5",
        "warning": "#F59E0B",
        "warning_light": "#FEF3C7",
        "error": "#EF4444",
        "error_light": "#FEE2E2",
        "info": "#3B82F6",
        "info_light": "#DBEAFE",
        
        # Score Colors
        "score_high": "#10B981",
        "score_medium": "#F59E0B",
        "score_low": "#EF4444",
    }


class CompactThemeConfig(ThemeConfig):
    """Compact mode theme configuration for power users."""
    
    SPACING = {
        "0": "0px",
        "1": "2px",
        "2": "4px",
        "3": "6px",
        "4": "8px",
        "5": "10px",
        "6": "12px",
        "8": "16px",
        "10": "20px",
        "12": "24px",
        "16": "32px",
        "20": "40px",
    }
    
    FONT_SIZES = {
        "xs": "11px",
        "sm": "12px",
        "base": "13px",
        "lg": "14px",
        "xl": "15px",
        "2xl": "18px",
        "3xl": "22px",
        "4xl": "26px",
    }


class ExecutiveThemeConfig(ThemeConfig):
    """Executive mode theme configuration - simplified interface."""
    
    COLORS = {
        # Primary Colors
        "primary": "#1E3A8A",  # Deep Navy
        "primary_dark": "#1E40AF",
        "primary_light": "#3B82F6",
        
        # Secondary Colors
        "secondary": "#059669",  # Emerald
        "accent": "#DC2626",  # Deep Red
        
        # Neutral Colors
        "background": "#FFFFFF",
        "surface": "#F3F4F6",
        "surface_alt": "#E5E7EB",
        "border": "#D1D5DB",
        "border_light": "#E5E7EB",
        
        # Text Colors
        "text_primary": "#111827",
        "text_secondary": "#4B5563",
        "text_tertiary": "#9CA3AF",
        "text_inverse": "#FFFFFF",
        
        # Status Colors
        "success": "#059669",
        "success_light": "#D1FAE5",
        "warning": "#D97706",
        "warning_light": "#FEF3C7",
        "error": "#DC2626",
        "error_light": "#FEE2E2",
        "info": "#2563EB",
        "info_light": "#DBEAFE",
        
        # Score Colors
        "score_high": "#059669",
        "score_medium": "#D97706",
        "score_low": "#DC2626",
    }


def get_theme_config(theme_mode: str = "light") -> ThemeConfig:
    """Get theme configuration based on mode."""
    if theme_mode == "dark":
        return DarkThemeConfig()
    elif theme_mode == "compact":
        return CompactThemeConfig()
    elif theme_mode == "executive":
        return ExecutiveThemeConfig()
    else:
        return ThemeConfig()


def apply_theme(theme_mode: str = "light"):
    """Apply theme to Streamlit application."""
    config = get_theme_config(theme_mode)
    
    # Custom CSS for theme
    custom_css = f"""
    <style>
    /* Typography */
    * {{
        font-family: {config.FONTS['primary']};
    }}
    
    h1, h2, h3, h4, h5, h6 {{
        font-family: {config.FONTS['heading']};
        font-weight: {config.FONT_WEIGHTS['semibold']};
        color: {config.COLORS['text_primary']};
    }}
    
    /* Colors */
    :root {{
        --primary: {config.COLORS['primary']};
        --primary-dark: {config.COLORS['primary_dark']};
        --primary-light: {config.COLORS['primary_light']};
        --secondary: {config.COLORS['secondary']};
        --accent: {config.COLORS['accent']};
        --background: {config.COLORS['background']};
        --surface: {config.COLORS['surface']};
        --surface-alt: {config.COLORS['surface_alt']};
        --border: {config.COLORS['border']};
        --border-light: {config.COLORS['border_light']};
        --text-primary: {config.COLORS['text_primary']};
        --text-secondary: {config.COLORS['text_secondary']};
        --text-tertiary: {config.COLORS['text_tertiary']};
        --success: {config.COLORS['success']};
        --warning: {config.COLORS['warning']};
        --error: {config.COLORS['error']};
        --info: {config.COLORS['info']};
    }}
    
    /* Spacing */
    .stApp {{
        background-color: {config.COLORS['background']};
    }}
    
    /* Cards */
    .card {{
        background-color: {config.COLORS['surface']};
        border: 1px solid {config.COLORS['border']};
        border-radius: {config.BORDER_RADIUS['lg']};
        box-shadow: {config.SHADOWS['md']};
        padding: {config.SPACING['6']};
        transition: box-shadow {config.TRANSITIONS['base']};
    }}
    
    .card:hover {{
        box-shadow: {config.SHADOWS['lg']};
    }}
    
    /* Buttons */
    .stButton > button {{
        border-radius: {config.BORDER_RADIUS['md']};
        font-weight: {config.FONT_WEIGHTS['medium']};
        transition: all {config.TRANSITIONS['base']};
    }}
    
    .stButton > button[kind="primary"] {{
        background-color: {config.COLORS['primary']};
        color: {config.COLORS['text_inverse']};
    }}
    
    .stButton > button[kind="primary"]:hover {{
        background-color: {config.COLORS['primary_dark']};
    }}
    
    /* Inputs */
    .stTextInput > div > div > input,
    .stSelectbox > div > div > select,
    .stTextArea > div > div > textarea {{
        border-radius: {config.BORDER_RADIUS['md']};
        border: 1px solid {config.COLORS['border']};
        transition: border-color {config.TRANSITIONS['base']};
    }}
    
    .stTextInput > div > div > input:focus,
    .stSelectbox > div > div > select:focus,
    .stTextArea > div > div > textarea:focus {{
        border-color: {config.COLORS['primary']};
        outline: none;
    }}
    
    /* Progress bars */
    .stProgress > div > div > div > div {{
        background-color: {config.COLORS['primary']};
    }}
    
    /* Metrics */
    .metric-card {{
        background: linear-gradient(135deg, {config.COLORS['primary']} 0%, {config.COLORS['primary_dark']} 100%);
        color: {config.COLORS['text_inverse']};
        border-radius: {config.BORDER_RADIUS['lg']};
        padding: {config.SPACING['6']};
        box-shadow: {config.SHADOWS['md']};
    }}
    
    /* Glassmorphism */
    .glass {{
        background: rgba(255, 255, 255, 0.8);
        backdrop-filter: blur(10px);
        -webkit-backdrop-filter: blur(10px);
        border: 1px solid rgba(255, 255, 255, 0.3);
    }}
    
    /* Scrollbar */
    ::-webkit-scrollbar {{
        width: 8px;
        height: 8px;
    }}
    
    ::-webkit-scrollbar-track {{
        background: {config.COLORS['surface']};
    }}
    
    ::-webkit-scrollbar-thumb {{
        background: {config.COLORS['border']};
        border-radius: {config.BORDER_RADIUS['full']};
    }}
    
    ::-webkit-scrollbar-thumb:hover {{
        background: {config.COLORS['border_light']};
    }}
    
    /* Animations */
    @keyframes fadeIn {{
        from {{ opacity: 0; }}
        to {{ opacity: 1; }}
    }}
    
    @keyframes slideUp {{
        from {{ 
            opacity: 0;
            transform: translateY(20px);
        }}
        to {{ 
            opacity: 1;
            transform: translateY(0);
        }}
    }}
    
    .fade-in {{
        animation: fadeIn {config.TRANSITIONS['base']};
    }}
    
    .slide-up {{
        animation: slideUp {config.TRANSITIONS['slow']};
    }}
    </style>
    """
    
    st.markdown(custom_css, unsafe_allow_html=True)
    logger.info(f"Applied {theme_mode} theme")


def get_color(name: str, theme_mode: str = "light") -> str:
    """Get color by name from theme."""
    config = get_theme_config(theme_mode)
    return config.COLORS.get(name, "#000000")


def get_spacing(name: str, theme_mode: str = "light") -> str:
    """Get spacing by name from theme."""
    config = get_theme_config(theme_mode)
    return config.SPACING.get(name, "0px")


def get_border_radius(name: str, theme_mode: str = "light") -> str:
    """Get border radius by name from theme."""
    config = get_theme_config(theme_mode)
    return config.BORDER_RADIUS.get(name, "0px")


def get_shadow(name: str, theme_mode: str = "light") -> str:
    """Get shadow by name from theme."""
    config = get_theme_config(theme_mode)
    return config.SHADOWS.get(name, "none")
