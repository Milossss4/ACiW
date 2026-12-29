-- Database per Service: osobna baza logiczna i dedykowana rola dla każdego mikroserwisu
-- Wykonywane automatycznie przy pierwszym starcie PostgreSQL w lokalnym klastrze K8s.

CREATE USER user_svc WITH PASSWORD 'user_svc_local_pw';
CREATE DATABASE user_db OWNER user_svc;
REVOKE CONNECT ON DATABASE user_db FROM PUBLIC;
GRANT CONNECT ON DATABASE user_db TO user_svc;

CREATE USER plan_svc WITH PASSWORD 'plan_svc_local_pw';
CREATE DATABASE workout_plan_db OWNER plan_svc;
REVOKE CONNECT ON DATABASE workout_plan_db FROM PUBLIC;
GRANT CONNECT ON DATABASE workout_plan_db TO plan_svc;

CREATE USER log_svc WITH PASSWORD 'log_svc_local_pw';
CREATE DATABASE training_log_db OWNER log_svc;
REVOKE CONNECT ON DATABASE training_log_db FROM PUBLIC;
GRANT CONNECT ON DATABASE training_log_db TO log_svc;

CREATE USER metrics_svc WITH PASSWORD 'metrics_svc_local_pw';
CREATE DATABASE body_metrics_db OWNER metrics_svc;
REVOKE CONNECT ON DATABASE body_metrics_db FROM PUBLIC;
GRANT CONNECT ON DATABASE body_metrics_db TO metrics_svc;

CREATE USER feed_svc WITH PASSWORD 'feed_svc_local_pw';
CREATE DATABASE social_feed_db OWNER feed_svc;
REVOKE CONNECT ON DATABASE social_feed_db FROM PUBLIC;
GRANT CONNECT ON DATABASE social_feed_db TO feed_svc;

CREATE USER notif_svc WITH PASSWORD 'notif_svc_local_pw';
CREATE DATABASE notification_db OWNER notif_svc;
REVOKE CONNECT ON DATABASE notification_db FROM PUBLIC;
GRANT CONNECT ON DATABASE notification_db TO notif_svc;

CREATE USER keycloak_user WITH PASSWORD 'keycloak_local_pw';
CREATE DATABASE keycloak_db OWNER keycloak_user;
REVOKE CONNECT ON DATABASE keycloak_db FROM PUBLIC;
GRANT CONNECT ON DATABASE keycloak_db TO keycloak_user;
