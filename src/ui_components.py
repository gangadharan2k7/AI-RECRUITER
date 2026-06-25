"""
Professional UI components for AI Recruiter V4.1
Enterprise-grade components inspired by LinkedIn Recruiter, SeekOut, Ashby, Eightfold
"""
import streamlit as st
import logging
from typing import Optional, List, Dict, Any
from .theme import get_color, get_spacing, get_border_radius, get_shadow, get_theme_config

logger = logging.getLogger(__name__)


def skeleton_loader(height: int = 100, count: int = 1):
    """
    Render skeleton loader placeholders.
    
    Args:
        height: Height of each skeleton in pixels
        count: Number of skeletons to render
    """
    st.markdown("""
    <style>
    .skeleton {
        background: linear-gradient(90deg, #f0f0f0 25%, #e0e0e0 50%, #f0f0f0 75%);
        background-size: 200% 100%;
        animation: shimmer 1.5s infinite;
        border-radius: 4px;
    }
    @keyframes shimmer {
        0% { background-position: 200% 0; }
        100% { background-position: -200% 0; }
    }
    </style>
    """, unsafe_allow_html=True)
    
    for _ in range(count):
        st.markdown(f'<div class="skeleton" style="height: {height}px; margin-bottom: 10px;"></div>', unsafe_allow_html=True)


def shimmer_text(width: str = "100%", height: str = "20px"):
    """
    Render shimmer text placeholder.
    
    Args:
        width: Width of the placeholder
        height: Height of the placeholder
    """
    st.markdown(f"""
    <div style="width: {width}; height: {height}; background: linear-gradient(90deg, #f0f0f0 25%, #e0e0e0 50%, #f0f0f0 75%);
    background-size: 200% 100%; animation: shimmer 1.5s infinite; border-radius: 4px;"></div>
    """, unsafe_allow_html=True)


def success_toast(message: str, duration: int = 3000):
    """
    Display success toast notification.
    
    Args:
        message: Success message
        duration: Duration in milliseconds
    """
    st.success(message)
    logger.info(f"Success toast: {message}")


def error_toast(message: str, duration: int = 3000):
    """
    Display error toast notification.
    
    Args:
        message: Error message
        duration: Duration in milliseconds
    """
    st.error(message)
    logger.error(f"Error toast: {message}")


def info_toast(message: str, duration: int = 3000):
    """
    Display info toast notification.
    
    Args:
        message: Info message
        duration: Duration in milliseconds
    """
    st.info(message)
    logger.info(f"Info toast: {message}")


def warning_toast(message: str, duration: int = 3000):
    """
    Display warning toast notification.
    
    Args:
        message: Warning message
        duration: Duration in milliseconds
    """
    st.warning(message)
    logger.warning(f"Warning toast: {message}")


def loading_spinner(message: str = "Loading..."):
    """
    Display loading spinner with message.
    
    Args:
        message: Loading message
    """
    with st.spinner(message):
        pass


def progress_bar(progress: float, message: str = ""):
    """
    Display progress bar with message.
    
    Args:
        progress: Progress value (0.0 to 1.0)
        message: Progress message
    """
    st.progress(progress)
    if message:
        st.caption(message)


def empty_state(
    icon: str = "📭",
    title: str = "No Data",
    description: str = "There is no data to display."
):
    """
    Display empty state screen.
    
    Args:
        icon: Icon to display
        title: Empty state title
        description: Empty state description
    """
    st.markdown(f"""
    <div style="text-align: center; padding: 40px;">
        <div style="font-size: 64px; margin-bottom: 20px;">{icon}</div>
        <h3 style="color: #666; margin-bottom: 10px;">{title}</h3>
        <p style="color: #999;">{description}</p>
    </div>
    """, unsafe_allow_html=True)


def button_with_loading(
    label: str,
    on_click: callable,
    loading_message: str = "Processing...",
    disabled: bool = False,
    **kwargs
):
    """
    Render button with loading state.
    
    Args:
        label: Button label
        on_click: Function to call on click
        loading_message: Message to show while loading
        disabled: Whether button is disabled
        **kwargs: Additional button arguments
    """
    if not disabled:
        if st.button(label, disabled=disabled, **kwargs):
            with st.spinner(loading_message):
                on_click()
    else:
        st.button(label, disabled=disabled, **kwargs)


def status_badge(
    status: str,
    color: str = "blue"
):
    """
    Render status badge.
    
    Args:
        status: Status text
        color: Badge color (blue, green, red, yellow, gray)
    """
    color_map = {
        "blue": "#2196F3",
        "green": "#4CAF50",
        "red": "#F44336",
        "yellow": "#FF9800",
        "gray": "#9E9E9E"
    }
    
    bg_color = color_map.get(color.lower(), "#2196F3")
    
    st.markdown(f"""
    <span style="background-color: {bg_color}; color: white; padding: 4px 12px; 
    border-radius: 12px; font-size: 12px; font-weight: 500;">{status}</span>
    """, unsafe_allow_html=True)


def metric_card(
    label: str,
    value: str,
    delta: Optional[str] = None,
    help: Optional[str] = None
):
    """
    Render metric card with styling.
    
    Args:
        label: Metric label
        value: Metric value
        delta: Optional delta value
        help: Optional help text
    """
    st.metric(label, value, delta, help)


def card(
    content: str,
    title: Optional[str] = None,
    icon: Optional[str] = None
):
    """
    Render content in a card.
    
    Args:
        content: Card content
        title: Optional card title
        icon: Optional card icon
    """
    header = ""
    if title:
        icon_str = f"{icon} " if icon else ""
        header = f"<h4>{icon_str}{title}</h4>"
    
    st.markdown(f"""
    <div style="border: 1px solid #e0e0e0; border-radius: 8px; padding: 20px; margin: 10px 0; background-color: #fafafa;">
        {header}
        <div>{content}</div>
    </div>
    """, unsafe_allow_html=True)


def divider():
    """Render horizontal divider."""
    st.markdown("<hr style='margin: 20px 0; border-color: #e0e0e0;'>", unsafe_allow_html=True)


def spacer(height: int = 20):
    """
    Render vertical spacer.
    
    Args:
        height: Height in pixels
    """
    st.markdown(f"<div style='height: {height}px;'></div>", unsafe_allow_html=True)


# ==================== ENTERPRISE COMPONENTS ====================

def enterprise_header(
    logo: str = "🎯 AI Recruiter",
    theme_mode: str = "light"
):
    """
    Render sticky enterprise navigation header.
    
    Args:
        logo: Logo text or icon
        theme_mode: Theme mode (light, dark, compact, executive)
    """
    config = get_theme_config(theme_mode)
    
    header_html = f"""
    <div style="
        position: sticky;
        top: 0;
        z-index: {config.Z_INDEX['sticky']};
        background: {config.COLORS['background']};
        border-bottom: 1px solid {config.COLORS['border']};
        padding: {config.SPACING['4']} {config.SPACING['8']};
        display: flex;
        align-items: center;
        justify-content: space-between;
        box-shadow: {config.SHADOWS['sm']};
    ">
        <div style="display: flex; align-items: center; gap: {config.SPACING['6']};">
            <div style="font-size: {config.FONT_SIZES['xl']}; font-weight: {config.FONT_WEIGHTS['bold']}; color: {config.COLORS['primary']};">
                {logo}
            </div>
        </div>
        <div style="display: flex; align-items: center; gap: {config.SPACING['4']};">
            <!-- Global Search -->
            <div style="position: relative;">
                <input type="text" placeholder="Search candidates..." style="
                    padding: {config.SPACING['2']} {config.SPACING['4']};
                    border: 1px solid {config.COLORS['border']};
                    border-radius: {config.BORDER_RADIUS['md']};
                    width: 300px;
                    font-family: {config.FONTS['primary']};
                    font-size: {config.FONT_SIZES['sm']};
                ">
            </div>
            <!-- Quick Actions -->
            <button style="
                padding: {config.SPACING['2']} {config.SPACING['4']};
                background: {config.COLORS['surface']};
                border: 1px solid {config.COLORS['border']};
                border-radius: {config.BORDER_RADIUS['md']};
                cursor: pointer;
                font-family: {config.FONTS['primary']};
                font-size: {config.FONT_SIZES['sm']};
            ">Upload</button>
            <!-- Theme Toggle -->
            <button style="
                padding: {config.SPACING['2']} {config.SPACING['4']};
                background: {config.COLORS['surface']};
                border: 1px solid {config.COLORS['border']};
                border-radius: {config.BORDER_RADIUS['md']};
                cursor: pointer;
                font-family: {config.FONTS['primary']};
                font-size: {config.FONT_SIZES['sm']};
            ">🌙</button>
        </div>
    </div>
    """
    
    st.markdown(header_html, unsafe_allow_html=True)


def enterprise_sidebar(
    active_section: str = "dashboard",
    theme_mode: str = "light"
):
    """
    Render professional left sidebar navigation.
    
    Args:
        active_section: Currently active section
        theme_mode: Theme mode (light, dark, compact, executive)
    """
    config = get_theme_config(theme_mode)
    
    sections = [
        {"id": "dashboard", "icon": "📊", "label": "Dashboard"},
        {"id": "explorer", "icon": "👥", "label": "Candidate Explorer"},
        {"id": "rankings", "icon": "🏆", "label": "AI Rankings"},
        {"id": "talent_pool", "icon": "🎯", "label": "Talent Pool"},
        {"id": "comparison", "icon": "🤝", "label": "Comparison Center"},
        {"id": "shortlists", "icon": "⭐", "label": "Shortlists"},
        {"id": "insights", "icon": "💡", "label": "Talent Insights"},
        {"id": "reports", "icon": "📈", "label": "Reports"},
        {"id": "copilot", "icon": "🤖", "label": "Recruiter Copilot"},
        {"id": "settings", "icon": "⚙️", "label": "Settings"},
        {"id": "diagnostics", "icon": "🔍", "label": "Diagnostics"},
    ]
    
    sidebar_html = f"""
    <div style="
        position: sticky;
        top: 0;
        height: 100vh;
        background: {config.COLORS['surface']};
        border-right: 1px solid {config.COLORS['border']};
        padding: {config.SPACING['6']};
        display: flex;
        flex-direction: column;
        gap: {config.SPACING['2']};
    ">
    """
    
    for section in sections:
        is_active = section["id"] == active_section
        bg_color = config.COLORS['primary'] if is_active else "transparent"
        text_color = config.COLORS['text_inverse'] if is_active else config.COLORS['text_primary']
        
        sidebar_html += f"""
        <div style="
            padding: {config.SPACING['3']} {config.SPACING['4']};
            background: {bg_color};
            border-radius: {config.BORDER_RADIUS['md']};
            cursor: pointer;
            display: flex;
            align-items: center;
            gap: {config.SPACING['3']};
            transition: all {config.TRANSITIONS['base']};
        ">
            <span style="font-size: {config.FONT_SIZES['lg']};">{section['icon']}</span>
            <span style="
                font-family: {config.FONTS['primary']};
                font-size: {config.FONT_SIZES['sm']};
                font-weight: {config.FONT_WEIGHTS['medium']};
                color: {text_color};
            ">{section['label']}</span>
        </div>
        """
    
    sidebar_html += "</div>"
    
    st.markdown(sidebar_html, unsafe_allow_html=True)


def action_bar(
    actions: List[Dict[str, Any]],
    theme_mode: str = "light"
):
    """
    Render sticky recruiter action bar.
    
    Args:
        actions: List of action dictionaries with 'label', 'icon', 'onclick' keys
        theme_mode: Theme mode (light, dark, compact, executive)
    """
    config = get_theme_config(theme_mode)
    
    bar_html = f"""
    <div style="
        position: sticky;
        top: 0;
        z-index: {config.Z_INDEX['sticky']};
        background: {config.COLORS['background']};
        border: 1px solid {config.COLORS['border']};
        border-radius: {config.BORDER_RADIUS['lg']};
        padding: {config.SPACING['4']};
        margin-bottom: {config.SPACING['6']};
        display: flex;
        align-items: center;
        gap: {config.SPACING['3']};
        box-shadow: {config.SHADOWS['md']};
    ">
    """
    
    for action in actions:
        bar_html += f"""
        <button style="
            padding: {config.SPACING['3']} {config.SPACING['5']};
            background: {config.COLORS['primary']};
            color: {config.COLORS['text_inverse']};
            border: none;
            border-radius: {config.BORDER_RADIUS['md']};
            cursor: pointer;
            font-family: {config.FONTS['primary']};
            font-size: {config.FONT_SIZES['sm']};
            font-weight: {config.FONT_WEIGHTS['medium']};
            display: flex;
            align-items: center;
            gap: {config.SPACING['2']};
            transition: all {config.TRANSITIONS['base']};
        ">
            <span>{action.get('icon', '')}</span>
            <span>{action['label']}</span>
        </button>
        """
    
    bar_html += "</div>"
    
    st.markdown(bar_html, unsafe_allow_html=True)


def premium_metric_card(
    label: str,
    value: str,
    delta: Optional[str] = None,
    trend: Optional[str] = None,
    color: str = "primary",
    theme_mode: str = "light"
):
    """
    Render premium KPI card with gradient and micro animations.
    
    Args:
        label: Metric label
        value: Metric value
        delta: Optional delta value
        trend: Trend direction (up, down, neutral)
        color: Card color (primary, success, warning, error)
        theme_mode: Theme mode (light, dark, compact, executive)
    """
    config = get_theme_config(theme_mode)
    
    color_map = {
        "primary": (config.COLORS['primary'], config.COLORS['primary_dark']),
        "success": (config.COLORS['success'], "#059669"),
        "warning": (config.COLORS['warning'], "#D97706"),
        "error": (config.COLORS['error'], "#DC2626"),
        "danger": (config.COLORS['error'], "#DC2626"),
    }
    
    start_color, end_color = color_map.get(color, color_map["primary"])
    
    trend_icon = ""
    if trend == "up":
        trend_icon = "📈"
    elif trend == "down":
        trend_icon = "📉"
    
    card_html = f"""
    <div style="
        background: linear-gradient(135deg, {start_color} 0%, {end_color} 100%);
        color: {config.COLORS['text_inverse']};
        border-radius: {config.BORDER_RADIUS['lg']};
        padding: {config.SPACING['6']};
        box-shadow: {config.SHADOWS['md']};
        transition: transform {config.TRANSITIONS['base']}, box-shadow {config.TRANSITIONS['base']};
        cursor: pointer;
    ">
        <div style="
            font-family: {config.FONTS['primary']};
            font-size: {config.FONT_SIZES['sm']};
            font-weight: {config.FONT_WEIGHTS['medium']};
            opacity: 0.9;
            margin-bottom: {config.SPACING['2']};
        ">{label}</div>
        <div style="
            font-family: {config.FONTS['heading']};
            font-size: {config.FONT_SIZES['3xl']};
            font-weight: {config.FONT_WEIGHTS['bold']};
            margin-bottom: {config.SPACING['2']};
        ">{value}</div>
        {f'<div style="font-size: {config.FONT_SIZES["sm"]}; display: flex; align-items: center; gap: {config.SPACING["1"]};">{trend_icon} {delta}</div>' if delta else ''}
    </div>
    """
    
    st.markdown(card_html, unsafe_allow_html=True)


def advanced_candidate_card(
    candidate: Dict[str, Any],
    theme_mode: str = "light"
):
    """
    Render advanced candidate card with hover states and quick actions.
    
    Args:
        candidate: Candidate dictionary
        theme_mode: Theme mode (light, dark, compact, executive)
    """
    config = get_theme_config(theme_mode)
    
    from src.utils import get_candidate_company
    # Extract candidate data
    name = candidate.get('candidate_id', 'Unknown')
    role = candidate.get('current_title', 'Unknown')
    raw_company = get_candidate_company(candidate)
    company = "⚠ Company Not Available" if raw_company == "Unknown" else raw_company
    location = candidate.get('location', 'Unknown')
    experience = candidate.get('years_of_experience', 0)
    final_score = candidate.get('final_score', 0)
    recommendation = candidate.get('overall_recommendation', 'Unknown')
    open_to_work = candidate.get('open_to_work', False)
    notice_period = candidate.get('notice_period', 0)
    response_rate = candidate.get('response_rate', 0)
    skills = candidate.get('normalized_skills', [])[:5]
    
    # Score color
    if final_score >= 80:
        score_color = config.COLORS['score_high']
    elif final_score >= 60:
        score_color = config.COLORS['score_medium']
    else:
        score_color = config.COLORS['score_low']
    
    card_html = f"""
    <div class="card" style="
        background: {config.COLORS['surface']};
        border: 1px solid {config.COLORS['border']};
        border-radius: {config.BORDER_RADIUS['lg']};
        padding: {config.SPACING['6']};
        box-shadow: {config.SHADOWS['md']};
        transition: all {config.TRANSITIONS['base']};
        cursor: pointer;
    ">
        <!-- Header -->
        <div style="display: flex; justify-content: space-between; align-items: start; margin-bottom: {config.SPACING['4']};">
            <div>
                <div style="
                    font-family: {config.FONTS['heading']};
                    font-size: {config.FONT_SIZES['lg']};
                    font-weight: {config.FONT_WEIGHTS['semibold']};
                    color: {config.COLORS['text_primary']};
                    margin-bottom: {config.SPACING['1']};
                ">{name}</div>
                <div style="
                    font-family: {config.FONTS['primary']};
                    font-size: {config.FONT_SIZES['sm']};
                    color: {config.COLORS['text_secondary']};
                ">{role} at {company}</div>
            </div>
            <div style="
                background: {score_color};
                color: {config.COLORS['text_inverse']};
                padding: {config.SPACING['2']} {config.SPACING['3']};
                border-radius: {config.BORDER_RADIUS['md']};
                font-family: {config.FONTS['heading']};
                font-size: {config.FONT_SIZES['lg']};
                font-weight: {config.FONT_WEIGHTS['bold']};
            ">{final_score}</div>
        </div>
        
        <!-- Details -->
        <div style="display: flex; gap: {config.SPACING['4']}; margin-bottom: {config.SPACING['4']}; font-size: {config.FONT_SIZES['xs']}; color: {config.COLORS['text_secondary']};">
            <span>📍 {location}</span>
            <span>💼 {experience} yrs</span>
            <span>⏰ {notice_period} days</span>
            <span>📧 {response_rate}%</span>
        </div>
        
        <!-- Skills -->
        <div style="display: flex; gap: {config.SPACING['2']}; flex-wrap: wrap; margin-bottom: {config.SPACING['4']};">
    """
    
    for skill in skills:
        card_html += f"""
        <span style="
            background: {config.COLORS['info_light']};
            color: {config.COLORS['info']};
            padding: {config.SPACING['1']} {config.SPACING['3']};
            border-radius: {config.BORDER_RADIUS['full']};
            font-size: {config.FONT_SIZES['xs']};
            font-weight: {config.FONT_WEIGHTS['medium']};
        ">{skill}</span>
        """
    
    card_html += f"""
        </div>
        
        <!-- Quick Actions -->
        <div style="display: flex; gap: {config.SPACING['2']};">
            <button style="
                padding: {config.SPACING['2']} {config.SPACING['4']};
                background: {config.COLORS['primary']};
                color: {config.COLORS['text_inverse']};
                border: none;
                border-radius: {config.BORDER_RADIUS['md']};
                font-size: {config.FONT_SIZES['xs']};
                cursor: pointer;
            ">View Profile</button>
            <button style="
                padding: {config.SPACING['2']} {config.SPACING['4']};
                background: {config.COLORS['surface_alt']};
                color: {config.COLORS['text_primary']};
                border: 1px solid {config.COLORS['border']};
                border-radius: {config.BORDER_RADIUS['md']};
                font-size: {config.FONT_SIZES['xs']};
                cursor: pointer;
            ">Compare</button>
            <button style="
                padding: {config.SPACING['2']} {config.SPACING['4']};
                background: {config.COLORS['surface_alt']};
                color: {config.COLORS['text_primary']};
                border: 1px solid {config.COLORS['border']};
                border-radius: {config.BORDER_RADIUS['md']};
                font-size: {config.FONT_SIZES['xs']};
                cursor: pointer;
            ">Shortlist</button>
        </div>
    </div>
    """
    
    st.markdown(card_html, unsafe_allow_html=True)
