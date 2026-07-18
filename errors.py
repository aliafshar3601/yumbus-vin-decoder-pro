from flask import jsonify,g
class ApiError(Exception):
    def __init__(self,code,message,status=400,details=None):
        super().__init__(message);self.code=code;self.message=message;self.status=status;self.details=details or {}
def success(data=None,meta=None,status=200):
    return jsonify(ok=True,request_id=g.request_id,data=data or {},meta=meta or {}),status
def error_response(error):
    response=jsonify(ok=False,request_id=g.request_id,error={"code":error.code,"message":error.message,"details":error.details})
    return response,error.status
