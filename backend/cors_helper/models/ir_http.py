from odoo import models
from odoo.http import request, Response

class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _post_dispatch(cls, response):
        """Add CORS headers to all responses"""
        response = super()._post_dispatch(response)
        
        if isinstance(response, Response):
            # Add CORS headers
            response.headers['Access-Control-Allow-Origin'] = '*'
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
            response.headers['Access-Control-Max-Age'] = '86400'
        
        return response

    @classmethod
    def _pre_dispatch(cls, rule, args):
        """Handle OPTIONS preflight requests"""
        if request.httprequest.method == 'OPTIONS':
            response = Response(status=200)
            response.headers['Access-Control-Allow-Origin'] = '*'
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
            response.headers['Access-Control-Max-Age'] = '86400'
            return response
        
        return super()._pre_dispatch(rule, args)