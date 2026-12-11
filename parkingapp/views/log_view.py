from ..models import OperationLog
from ..utils import services
from ..utils.decorators import login_required_json
from ..utils.response import ajax, ok
from ..utils.serializers import log_to_dict


@login_required_json
@ajax
def log_list(request):
    qs = OperationLog.objects.select_related("operator").all().order_by("-id")
    page_obj, page_info = services.paginate(qs, request)
    return ok({"items": [log_to_dict(l) for l in page_obj], "pagination": page_info})
