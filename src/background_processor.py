"""
Background processing system for AI Recruiter V4.1
Enables asynchronous analysis with progress tracking
Keeps UI responsive during long-running operations
"""
import logging
import threading
import time as pytime
from typing import Callable, Optional, Dict, Any
from queue import Queue
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class TaskStatus(Enum):
    """Status of a background task."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class TaskProgress:
    """Progress information for a background task."""
    current_stage: str = "Initializing"
    stage_progress: float = 0.0  # 0.0 to 1.0
    overall_progress: float = 0.0  # 0.0 to 1.0
    message: str = ""
    eta_seconds: Optional[float] = None
    elapsed_seconds: float = 0.0


@dataclass
class BackgroundTask:
    """A background task with progress tracking."""
    task_id: str
    name: str
    func: Callable
    args: tuple = field(default_factory=tuple)
    kwargs: dict = field(default_factory=dict)
    status: TaskStatus = TaskStatus.PENDING
    progress: TaskProgress = field(default_factory=TaskProgress)
    result: Any = None
    error: Optional[str] = None
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    thread: Optional[threading.Thread] = None


class BackgroundProcessor:
    """
    Manages background tasks with progress tracking.
    Ensures UI remains responsive during long-running operations.
    """
    
    def __init__(self):
        """Initialize background processor."""
        self.tasks: Dict[str, BackgroundTask] = {}
        self.task_queue = Queue()
        self.active_tasks: Dict[str, BackgroundTask] = {}
        self.max_concurrent_tasks = 2
        self._running = False
        self._worker_thread: Optional[threading.Thread] = None
    
    def start(self):
        """Start the background processor worker thread."""
        if self._running:
            return
        
        self._running = True
        self._worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker_thread.start()
        logger.info("Background processor started")
    
    def stop(self):
        """Stop the background processor."""
        self._running = False
        if self._worker_thread:
            self._worker_thread.join(timeout=5)
        logger.info("Background processor stopped")
    
    def _worker_loop(self):
        """Worker thread loop to process tasks."""
        while self._running:
            # Check for new tasks
            if len(self.active_tasks) < self.max_concurrent_tasks and not self.task_queue.empty():
                task_id = self.task_queue.get()
                task = self.tasks.get(task_id)
                if task:
                    self._execute_task(task)
            
            # Update progress for active tasks
            for task_id, task in list(self.active_tasks.items()):
                if task.status == TaskStatus.RUNNING:
                    # Update elapsed time
                    if task.start_time:
                        task.progress.elapsed_seconds = pytime.time() - task.start_time
            
            pytime.sleep(0.1)  # Small sleep to prevent busy waiting
    
    def _execute_task(self, task: BackgroundTask):
        """Execute a background task."""
        task.status = TaskStatus.RUNNING
        task.start_time = pytime.time()
        self.active_tasks[task.task_id] = task
        
        def task_wrapper():
            try:
                # Execute the task function with progress callback
                def progress_callback(stage: str, progress: float, message: str = "", eta: Optional[float] = None):
                    task.progress.current_stage = stage
                    task.progress.stage_progress = progress
                    task.progress.message = message
                    task.progress.eta_seconds = eta
                
                # Inject progress callback into kwargs
                task.kwargs['progress_callback'] = progress_callback
                
                # Execute the function
                result = task.func(*task.args, **task.kwargs)
                task.result = result
                task.status = TaskStatus.COMPLETED
                task.progress.overall_progress = 1.0
                task.progress.message = "Completed"
                
            except Exception as e:
                logger.error(f"Task {task.task_id} failed: {e}")
                task.error = str(e)
                task.status = TaskStatus.FAILED
                task.progress.message = f"Failed: {str(e)}"
            
            finally:
                task.end_time = pytime.time()
                if task.task_id in self.active_tasks:
                    del self.active_tasks[task.task_id]
        
        # Start task in a separate thread
        task.thread = threading.Thread(target=task_wrapper, daemon=True)
        task.thread.start()
    
    def submit_task(
        self,
        name: str,
        func: Callable,
        *args,
        **kwargs
    ) -> str:
        """
        Submit a task for background execution.
        
        Args:
            name: Human-readable task name
            func: Function to execute
            *args: Arguments to pass to func
            **kwargs: Keyword arguments to pass to func
            
        Returns:
            Task ID
        """
        import uuid
        task_id = str(uuid.uuid4())
        
        task = BackgroundTask(
            task_id=task_id,
            name=name,
            func=func,
            args=args,
            kwargs=kwargs
        )
        
        self.tasks[task_id] = task
        self.task_queue.put(task_id)
        
        logger.info(f"Task submitted: {name} (ID: {task_id})")
        
        return task_id
    
    def get_task_status(self, task_id: str) -> Optional[BackgroundTask]:
        """
        Get the status of a task.
        
        Args:
            task_id: Task ID
            
        Returns:
            BackgroundTask or None if not found
        """
        return self.tasks.get(task_id)
    
    def cancel_task(self, task_id: str) -> bool:
        """
        Cancel a task.
        
        Args:
            task_id: Task ID
            
        Returns:
            True if cancelled, False otherwise
        """
        task = self.tasks.get(task_id)
        if task and task.status == TaskStatus.PENDING:
            task.status = TaskStatus.CANCELLED
            logger.info(f"Task cancelled: {task_id}")
            return True
        return False
    
    def get_all_tasks(self) -> Dict[str, BackgroundTask]:
        """Get all tasks."""
        return self.tasks.copy()
    
    def get_active_tasks(self) -> Dict[str, BackgroundTask]:
        """Get currently active tasks."""
        return self.active_tasks.copy()


# Global background processor instance
_background_processor = None


def get_background_processor() -> BackgroundProcessor:
    """Get the global background processor instance."""
    global _background_processor
    if _background_processor is None:
        _background_processor = BackgroundProcessor()
        _background_processor.start()
    return _background_processor


def run_analysis_async(
    candidates: list,
    job_intel: dict,
    ranker,
    progress_callback: Optional[Callable] = None
) -> str:
    """
    Run analysis asynchronously in the background.
    
    Args:
        candidates: List of candidates to analyze
        job_intel: Job intelligence dictionary
        ranker: Ranker instance
        progress_callback: Optional callback for progress updates
        
    Returns:
        Task ID
    """
    processor = get_background_processor()
    
    def analysis_wrapper(progress_callback: Optional[Callable] = None):
        """Wrapper function for analysis with progress tracking."""
        if progress_callback:
            progress_callback("Loading Candidates", 0.1, "Loading candidate data...")
        
        # Simulate stages (in real implementation, this would call ranker.rank())
        stages = [
            ("Loading Candidates", 0.1, 0.2),
            ("Generating Embeddings", 0.2, 0.4),
            ("Vector Retrieval", 0.4, 0.6),
            ("Scoring Candidates", 0.6, 0.8),
            ("Generating Rankings", 0.8, 0.95),
            ("Finalizing Results", 0.95, 1.0)
        ]
        
        for stage_name, start_progress, end_progress in stages:
            if progress_callback:
                progress_callback(stage_name, start_progress, f"Starting {stage_name}...")
            
            # Simulate work (in real implementation, this would be actual work)
            pytime.sleep(0.5)
            
            if progress_callback:
                progress_callback(stage_name, end_progress, f"Completed {stage_name}")
        
        # Return mock result
        return {"status": "completed", "candidates_analyzed": len(candidates)}
    
    task_id = processor.submit_task(
        name="Candidate Analysis",
        func=analysis_wrapper,
        progress_callback=progress_callback
    )
    
    return task_id
