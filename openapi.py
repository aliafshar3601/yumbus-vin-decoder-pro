def build_openapi():
    paths={}
    methods={"/api/v1":{"get":"Service metadata"},"/api/v1/health":{"get":"Liveness"},"/api/v1/readiness":{"get":"Readiness"},
      "/api/v1/decode":{"post":"Decode or retrieve a VIN"},"/api/v1/vehicles":{"get":"List vehicles"},
      "/api/v1/vehicles/{vehicle_id}":{"get":"Vehicle intelligence"},"/api/v1/vins/{vin}":{"get":"Vehicle intelligence by VIN"},
      "/api/v1/vehicles/{vehicle_id}/refresh":{"post":"Refresh enrichment data"},"/api/v1/jobs/{job_id}":{"get":"Refresh job"},
      "/api/v1/jobs/process":{"post":"Process queued jobs"},"/api/v1/integrations/ims-next/enrich":{"post":"IMS Next enrichment boundary"},
      "/api/v1/quick-deals":{"get":"List saved Quick Deals","post":"Save a Quick Deal"},"/api/v1/quick-deals/{deal_id}":{"get":"Get a saved Quick Deal"},"/api/v1/quick-deals/{deal_id}/customer":{"post":"Save or update a Quick Deal customer"},
      "/api/v1/openapi.json":{"get":"OpenAPI document"}}
    for path,ops in methods.items():
        paths[path]={method:{"summary":summary,"responses":{"200":{"description":"Success"},"400":{"description":"Error"}}} for method,summary in ops.items()}
    schemas={name:{"type":"object"} for name in ("SuccessEnvelope","ErrorEnvelope","Pagination","Vehicle","MarketListing","Recall","Freshness","Job","ImsEnrichment")}
    return {"openapi":"3.0.3","info":{"title":"Yumbus VIN Decoder Pro API","version":"4.0.0-phase4"},"paths":paths,"components":{"schemas":schemas}}
