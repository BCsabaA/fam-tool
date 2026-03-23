import sys
import time
import os
from functools import wraps

CYAN = '\033[96m'
GREEN = '\033[92m'
YELLOW = '\033[93m'
MAGENTA = '\033[95m'
RESET = '\033[0m'

# Globális kapcsoló a terminálból (pl. SMART_DEBUG=1 python run.py)
GLOBAL_DEBUG_ENABLED = os.environ.get('SMART_DEBUG', 'False').lower() in ('true', '1', 't', 'yes')

def smart_debug(show_args=True, show_time=True, show_return=True, show_locals=True, force_enable=False):
    def decorator(func):
        if not GLOBAL_DEBUG_ENABLED and not force_enable:
            return func

        @wraps(func)
        def wrapper(*args, **kwargs):
            func_name = f"{CYAN}{func.__name__}{RESET}"
            
            if show_args:
                args_repr = [repr(a) for a in args]
                kwargs_repr = [f"{k}={v!r}" for k, v in kwargs.items()]
                signature = ", ".join(args_repr + kwargs_repr)
                print(f"[DEBUG] CALL    -> {func_name}({signature})")
            
            captured_locals = {}

            if show_locals:
                def tracer(frame, event, arg):
                    if frame.f_code == func.__code__ and event == 'return':
                        captured_locals.update(frame.f_locals)
                    return tracer

                old_trace = sys.gettrace()
                sys.settrace(tracer)
            
            start_time = time.perf_counter()
            
            try:
                result = func(*args, **kwargs)
            finally:
                if show_locals:
                    sys.settrace(old_trace)
            
            end_time = time.perf_counter()
            
            if show_locals and captured_locals:
                print(f"[DEBUG] LOCALS  -- Internal state of {func_name}:")
                for var_name, var_value in captured_locals.items():
                    var_type = type(var_value).__name__
                    print(f"        {MAGENTA}{var_name}{RESET} = {var_value!r} ({var_type})")
            
            if show_return:
                print(f"[DEBUG] RETURN  <- {func_name} returned: {GREEN}{result!r}{RESET}")
                
            if show_time:
                run_time = end_time - start_time
                print(f"[DEBUG] TIME    -- {func_name} executed in: {YELLOW}{run_time:.4f} s{RESET}")
            
            return result
        return wrapper
    return decorator