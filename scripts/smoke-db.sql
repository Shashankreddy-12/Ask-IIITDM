\set ON_ERROR_STOP on
SELECT version();
SELECT extversion FROM pg_extension WHERE extname = 'vector';
SELECT '[1,2,3]'::vector <-> '[4,6,3]'::vector AS l2_distance;
