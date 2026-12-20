import math
import numbers
def json_safe(value):
    if hasattr(value,'item'):
        return json_safe(value.item())
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k,v in value.items()}
    if isinstance(value, (list,tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, numbers.Real):
        return value.item() if hasattr(value,'item') and math.isfinite(value) else (value if math.isfinite(value) else None)
    return value
