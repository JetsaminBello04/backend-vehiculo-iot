-- ============================================================================
-- Plataforma IoT de Control Vehicular - Esquema Amazon RDS MySQL 8 (14 Tablas)
-- Desarrollado por Jetsamin Bello Gonzales · Plataforma de Control IoT · 2026
-- ============================================================================
-- Compatible al 100 % con Amazon RDS MySQL 8:
--   * Motor InnoDB y utf8mb4_unicode_ci en todas las tablas.
--   * Sin clausulas DEFINER ni privilegios SUPER.
--   * Sin sentencias destructivas DROP DATABASE en el script principal.
--   * Procedimientos almacenados con SQL SECURITY INVOKER (0 DEFINER / 0 SUPER).
-- ============================================================================

CREATE DATABASE IF NOT EXISTS vehiculo_iot
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE vehiculo_iot;

-- ----------------------------------------------------------------------------
-- 1. cuentas_usuario
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cuentas_usuario (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    nombre VARCHAR(120) NOT NULL,
    email VARCHAR(150) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    rol ENUM('ADMIN', 'OPERADOR', 'INVITADO') NOT NULL DEFAULT 'OPERADOR',
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    version_token INT UNSIGNED NOT NULL DEFAULT 1,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actualizado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uk_cuentas_email (email),
    KEY idx_cuentas_rol_activo (rol, activo)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 2. tokens_revocados
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tokens_revocados (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    jti CHAR(36) NOT NULL,
    usuario_id BIGINT UNSIGNED NOT NULL,
    tipo_token ENUM('ACCESS', 'REFRESH') NOT NULL DEFAULT 'REFRESH',
    motivo VARCHAR(120) NULL,
    revocado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expira_en TIMESTAMP NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uk_tokens_jti (jti),
    KEY idx_tokens_usuario (usuario_id),
    KEY idx_tokens_expira (expira_en),
    CONSTRAINT fk_tokens_usuario
        FOREIGN KEY (usuario_id) REFERENCES cuentas_usuario(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 3. catalogo_modelos
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS catalogo_modelos (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    clave_modelo VARCHAR(40) NOT NULL,
    nombre_comercial VARCHAR(120) NOT NULL,
    descripcion VARCHAR(255) NOT NULL DEFAULT '',
    url_ilustracion VARCHAR(512) NULL,
    especificaciones_json JSON NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actualizado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uk_modelos_clave (clave_modelo),
    UNIQUE KEY uk_modelos_nombre (nombre_comercial),
    KEY idx_modelos_activo (activo)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 4. capacidades_modelo
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS capacidades_modelo (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    modelo_id BIGINT UNSIGNED NOT NULL,
    codigo_fisico INT NOT NULL,
    nombre_base VARCHAR(80) NOT NULL,
    descripcion VARCHAR(255) NOT NULL DEFAULT '',
    categoria ENUM('DESPLAZAMIENTO', 'MECANISMO', 'AUXILIAR', 'EMERGENCIA') NOT NULL DEFAULT 'DESPLAZAMIENTO',
    admite_pulso BOOLEAN NOT NULL DEFAULT TRUE,
    habilitado_invitado_base BOOLEAN NOT NULL DEFAULT FALSE,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (id),
    UNIQUE KEY uk_capacidad_modelo_codigo (modelo_id, codigo_fisico),
    KEY idx_capacidad_modelo_activo (modelo_id, activo),
    CONSTRAINT chk_capacidad_codigo_positivo CHECK (codigo_fisico > 0),
    CONSTRAINT fk_capacidad_modelo
        FOREIGN KEY (modelo_id) REFERENCES catalogo_modelos(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 5. unidades_iot
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS unidades_iot (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    nombre VARCHAR(120) NOT NULL,
    modelo_id BIGINT UNSIGNED NULL,
    modelo_texto VARCHAR(120) NOT NULL DEFAULT '',
    numero_serie VARCHAR(64) NULL,
    controlador_hw VARCHAR(60) NOT NULL DEFAULT 'ESP32',
    descripcion VARCHAR(255) NOT NULL DEFAULT '',
    estado_comercial ENUM('DISPONIBLE', 'EXHIBICION', 'VENDIDO', 'INACTIVO') NOT NULL DEFAULT 'DISPONIBLE',
    propietario_id BIGINT UNSIGNED NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    dado_baja_en TIMESTAMP NULL DEFAULT NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uk_unidades_serie (numero_serie),
    KEY idx_unidades_modelo (modelo_id),
    KEY idx_unidades_propietario (propietario_id),
    KEY idx_unidades_estado (estado_comercial, activo),
    CONSTRAINT fk_unidades_modelo
        FOREIGN KEY (modelo_id) REFERENCES catalogo_modelos(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT fk_unidades_propietario
        FOREIGN KEY (propietario_id) REFERENCES cuentas_usuario(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 6. trazabilidad_propietarios
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS trazabilidad_propietarios (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    vehiculo_id BIGINT UNSIGNED NOT NULL,
    propietario_anterior_id BIGINT UNSIGNED NULL,
    propietario_nuevo_id BIGINT UNSIGNED NULL,
    asignado_por_id BIGINT UNSIGNED NULL,
    motivo VARCHAR(255) NOT NULL DEFAULT '',
    asignado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_trazabilidad_vehiculo (vehiculo_id, asignado_en DESC),
    CONSTRAINT fk_traz_vehiculo
        FOREIGN KEY (vehiculo_id) REFERENCES unidades_iot(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_traz_anterior
        FOREIGN KEY (propietario_anterior_id) REFERENCES cuentas_usuario(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE,
    CONSTRAINT fk_traz_nuevo
        FOREIGN KEY (propietario_nuevo_id) REFERENCES cuentas_usuario(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE,
    CONSTRAINT fk_traz_asignado_por
        FOREIGN KEY (asignado_por_id) REFERENCES cuentas_usuario(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 7. comandos_unidad (unifica base continuos + presets temporizados >= 100)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS comandos_unidad (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    vehiculo_id BIGINT UNSIGNED NOT NULL,
    codigo_logico INT NOT NULL,
    codigo_fisico INT NOT NULL,
    nombre VARCHAR(80) NOT NULL,
    descripcion VARCHAR(255) NOT NULL DEFAULT '',
    categoria ENUM('DESPLAZAMIENTO', 'MECANISMO', 'AUXILIAR', 'EMERGENCIA') NOT NULL DEFAULT 'DESPLAZAMIENTO',
    protegido BOOLEAN NOT NULL DEFAULT FALSE,
    duracion_ms INT UNSIGNED NULL DEFAULT NULL,
    permitido_invitado BOOLEAN NOT NULL DEFAULT FALSE,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (id),
    UNIQUE KEY uk_comando_vehiculo_codigo (vehiculo_id, codigo_logico),
    UNIQUE KEY uk_comando_vehiculo_nombre (vehiculo_id, nombre),
    KEY idx_comando_vehiculo_fisico (vehiculo_id, codigo_fisico),
    KEY idx_comando_invitado (vehiculo_id, permitido_invitado, activo),
    CONSTRAINT chk_comando_fisico_pos CHECK (codigo_fisico > 0),
    CONSTRAINT chk_comando_duracion_rango CHECK (duracion_ms IS NULL OR (duracion_ms >= 1 AND duracion_ms <= 10000)),
    CONSTRAINT fk_comando_unidad
        FOREIGN KEY (vehiculo_id) REFERENCES unidades_iot(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 8. telemetria_instantanea
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS telemetria_instantanea (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    vehiculo_id BIGINT UNSIGNED NOT NULL,
    ultimo_comando_id BIGINT UNSIGNED NULL,
    hw_en_linea BOOLEAN NOT NULL DEFAULT FALSE,
    actualizado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uk_telemetria_vehiculo (vehiculo_id),
    CONSTRAINT fk_telemetria_vehiculo
        FOREIGN KEY (vehiculo_id) REFERENCES unidades_iot(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_telemetria_comando
        FOREIGN KEY (ultimo_comando_id) REFERENCES comandos_unidad(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 9. historial_comandos
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS historial_comandos (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    vehiculo_id BIGINT UNSIGNED NOT NULL,
    comando_id BIGINT UNSIGNED NULL,
    usuario_id BIGINT UNSIGNED NULL,
    codigo_fisico INT NOT NULL,
    origen VARCHAR(40) NOT NULL DEFAULT 'WEB',
    estado VARCHAR(40) NOT NULL DEFAULT 'ACEPTADO',
    duracion_ms INT UNSIGNED NULL DEFAULT NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_historial_vehiculo_fecha (vehiculo_id, creado_en DESC, id DESC),
    KEY idx_historial_origen (vehiculo_id, origen),
    CONSTRAINT fk_hist_vehiculo
        FOREIGN KEY (vehiculo_id) REFERENCES unidades_iot(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_hist_comando
        FOREIGN KEY (comando_id) REFERENCES comandos_unidad(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE,
    CONSTRAINT fk_hist_usuario
        FOREIGN KEY (usuario_id) REFERENCES cuentas_usuario(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 10. rutinas_autonomas
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS rutinas_autonomas (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    vehiculo_id BIGINT UNSIGNED NOT NULL,
    modelo_id BIGINT UNSIGNED NULL,
    nombre VARCHAR(100) NOT NULL,
    descripcion VARCHAR(255) NOT NULL DEFAULT '',
    ambito ENUM('FABRICA', 'PRIVADA') NOT NULL DEFAULT 'FABRICA',
    propietario_id BIGINT UNSIGNED NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_rutinas_vehiculo (vehiculo_id, activo),
    KEY idx_rutinas_propietario (propietario_id),
    CONSTRAINT chk_rutina_ambito_propietario CHECK (
        (ambito = 'FABRICA' AND propietario_id IS NULL)
        OR (ambito = 'PRIVADA' AND propietario_id IS NOT NULL)
    ),
    CONSTRAINT fk_rutina_vehiculo
        FOREIGN KEY (vehiculo_id) REFERENCES unidades_iot(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_rutina_modelo
        FOREIGN KEY (modelo_id) REFERENCES catalogo_modelos(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT fk_rutina_propietario
        FOREIGN KEY (propietario_id) REFERENCES cuentas_usuario(id)
        ON DELETE RESTRICT
        ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 11. pasos_rutina
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pasos_rutina (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    rutina_id BIGINT UNSIGNED NOT NULL,
    comando_id BIGINT UNSIGNED NOT NULL,
    orden INT NOT NULL,
    duracion_ms INT UNSIGNED NOT NULL,
    pausa_ms INT UNSIGNED NOT NULL DEFAULT 0,
    PRIMARY KEY (id),
    UNIQUE KEY uk_paso_rutina_orden (rutina_id, orden),
    CONSTRAINT chk_paso_orden_pos CHECK (orden > 0),
    CONSTRAINT chk_paso_duracion CHECK (duracion_ms >= 1 AND duracion_ms <= 10000),
    CONSTRAINT chk_paso_pausa CHECK (pausa_ms <= 10000),
    CONSTRAINT fk_paso_rutina
        FOREIGN KEY (rutina_id) REFERENCES rutinas_autonomas(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_paso_comando
        FOREIGN KEY (comando_id) REFERENCES comandos_unidad(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 12. reservas_exhibicion (bloqueo exclusivo por unidad mediante columna STORED)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS reservas_exhibicion (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    vehiculo_id BIGINT UNSIGNED NOT NULL,
    usuario_invitado_id BIGINT UNSIGNED NULL,
    identificador_visitante VARCHAR(80) NOT NULL,
    estado ENUM('ACTIVA', 'FINALIZADA', 'EXPIRADA', 'CANCELADA') NOT NULL DEFAULT 'ACTIVA',
    duracion_seg INT UNSIGNED NOT NULL DEFAULT 180,
    inicia_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expira_en TIMESTAMP NOT NULL,
    cerrada_en TIMESTAMP NULL DEFAULT NULL,
    bloqueo_unidad_activa BIGINT UNSIGNED GENERATED ALWAYS AS (
        IF(estado = 'ACTIVA', vehiculo_id, NULL)
    ) STORED,
    PRIMARY KEY (id),
    UNIQUE KEY uk_reserva_activa_unidad (bloqueo_unidad_activa),
    KEY idx_reserva_vehiculo_estado (vehiculo_id, estado),
    KEY idx_reserva_expiracion (estado, expira_en),
    CONSTRAINT chk_reserva_duracion CHECK (duracion_seg BETWEEN 30 AND 3600),
    CONSTRAINT chk_reserva_fechas CHECK (expira_en > inicia_en),
    CONSTRAINT fk_reserva_vehiculo
        FOREIGN KEY (vehiculo_id) REFERENCES unidades_iot(id)
        ON DELETE RESTRICT
        ON UPDATE RESTRICT,
    CONSTRAINT fk_reserva_usuario_inv
        FOREIGN KEY (usuario_invitado_id) REFERENCES cuentas_usuario(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 13. pases_soporte
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pases_soporte (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    vehiculo_id BIGINT UNSIGNED NOT NULL,
    propietario_id BIGINT UNSIGNED NOT NULL,
    admin_autorizado_id BIGINT UNSIGNED NULL,
    motivo VARCHAR(255) NOT NULL,
    estado ENUM('ACTIVO', 'REVOCADO', 'EXPIRADO', 'FINALIZADO') NOT NULL DEFAULT 'ACTIVO',
    duracion_min INT UNSIGNED NOT NULL,
    inicia_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expira_en TIMESTAMP NOT NULL,
    revocado_en TIMESTAMP NULL DEFAULT NULL,
    revocado_por_id BIGINT UNSIGNED NULL,
    PRIMARY KEY (id),
    KEY idx_pase_vehiculo_estado (vehiculo_id, estado, expira_en),
    CONSTRAINT chk_pase_fechas CHECK (expira_en > inicia_en),
    CONSTRAINT fk_pase_vehiculo
        FOREIGN KEY (vehiculo_id) REFERENCES unidades_iot(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_pase_propietario
        FOREIGN KEY (propietario_id) REFERENCES cuentas_usuario(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT fk_pase_admin
        FOREIGN KEY (admin_autorizado_id) REFERENCES cuentas_usuario(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE,
    CONSTRAINT fk_pase_revocado_por
        FOREIGN KEY (revocado_por_id) REFERENCES cuentas_usuario(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 14. bitacora_auditoria
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bitacora_auditoria (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    usuario_id BIGINT UNSIGNED NULL,
    rol_actor ENUM('ADMIN', 'OPERADOR', 'INVITADO', 'SISTEMA') NOT NULL DEFAULT 'SISTEMA',
    accion VARCHAR(80) NOT NULL,
    recurso_tipo VARCHAR(50) NOT NULL,
    recurso_id VARCHAR(64) NULL,
    resultado ENUM('EXITO', 'DENEGADO', 'ERROR') NOT NULL DEFAULT 'EXITO',
    detalle_json JSON NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_bitacora_fecha (creado_en DESC),
    KEY idx_bitacora_actor (usuario_id, creado_en DESC),
    KEY idx_bitacora_recurso (recurso_tipo, recurso_id),
    KEY idx_bitacora_accion (accion),
    CONSTRAINT fk_bitacora_cuenta
        FOREIGN KEY (usuario_id) REFERENCES cuentas_usuario(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- DATOS SEMILLA (SOLO VALIDACION INICIAL - CAMBIAR CONTRASENAS EN PRODUCCION)
-- ============================================================================
-- ADVERTENCIA DE SEGURIDAD PARA PRODUCCION (AWS EC2 + AMAZON RDS):
--   1. Reemplaza las contrasenas semilla de `admin@orchid-iot.local` y
--      `operador@orchid-iot.local` con hashes bcrypt fuertes antes de exponer.
--   2. La cuenta de sistema `invitado@orchid-iot.local` respalda las sesiones
--      efimeras de exhibicion y esta protegida contra baja/cambio de rol.
--   3. Genera JWT_SECRET y HARDWARE_WS_TOKEN criptograficos unicos en `.env`.
--
-- Contrasenas solo para pruebas iniciales:
--   admin@orchid-iot.local    -> AdminOrchid2026!
--   operador@orchid-iot.local -> OperadorOrchid2026!
-- ============================================================================

INSERT INTO cuentas_usuario (id, nombre, email, password_hash, rol, activo, version_token)
VALUES
    (1, 'Administracion Orquidea', 'admin@orchid-iot.local',    '$2b$12$h8jcP3B4DPW0NdMvHgXCB.CRkAAyBAjkmxqgoAUbk/eiZqidQS6HO', 'ADMIN',    TRUE, 1),
    (2, 'Propietario Demo',        'operador@orchid-iot.local', '$2b$12$olDhEPRxFpGnQGOBfcGtcuw/NAdi7WD4Il7r.MtzRfIugHHMPlc22', 'OPERADOR', TRUE, 1),
    (3, 'Visitante Exhibicion',    'invitado@orchid-iot.local', '$2b$12$SRGhi0t47QIs.Z8NbEIU2u66DdKuhlxmDHBNuxGiYCQGXwPgsdOWq', 'INVITADO', TRUE, 1)
ON DUPLICATE KEY UPDATE
    nombre = VALUES(nombre),
    rol = VALUES(rol),
    activo = VALUES(activo);

INSERT INTO catalogo_modelos (id, clave_modelo, nombre_comercial, descripcion, url_ilustracion, activo)
VALUES
    (1, 'ORQ-GRUA-14F', 'Grua Orquidea IoT 14 Funciones', 'Unidad articulada sobre orugas con brazo, pala, iluminacion LED y sonido', './assets/modelo-orquidea-grua.svg', TRUE),
    (2, 'ORQ-ROVER-4WD', 'Rover Lavanda 4WD', 'Vehiculo explorador 4WD con telemetria WSS y sensores multimodales', './assets/modelo-lavanda-rover.svg', TRUE)
ON DUPLICATE KEY UPDATE
    nombre_comercial = VALUES(nombre_comercial),
    descripcion = VALUES(descripcion),
    url_ilustracion = VALUES(url_ilustracion);

INSERT INTO capacidades_modelo (modelo_id, codigo_fisico, nombre_base, descripcion, categoria, admite_pulso, habilitado_invitado_base, activo)
VALUES
    (1, 1,  'Avanzar',            'Desplazamiento frontal continuo',            'DESPLAZAMIENTO', TRUE,  TRUE,  TRUE),
    (1, 2,  'Retroceder',         'Desplazamiento en reversa',                  'DESPLAZAMIENTO', TRUE,  TRUE,  TRUE),
    (1, 3,  'Girar izquierda',    'Rotacion de plataforma hacia la izquierda',  'DESPLAZAMIENTO', TRUE,  TRUE,  TRUE),
    (1, 4,  'Girar derecha',      'Rotacion de plataforma hacia la derecha',    'DESPLAZAMIENTO', TRUE,  TRUE,  TRUE),
    (1, 5,  'Alzar pala',         'Elevacion del brazo mecanico',               'MECANISMO',      TRUE,  TRUE,  TRUE),
    (1, 6,  'Bajar pala',         'Descenso del brazo mecanico',                'MECANISMO',      TRUE,  TRUE,  TRUE),
    (1, 7,  'Diagonal derecha',   'Avance diagonal hacia la derecha',           'DESPLAZAMIENTO', TRUE,  TRUE,  TRUE),
    (1, 8,  'Diagonal izquierda', 'Avance diagonal hacia la izquierda',         'DESPLAZAMIENTO', TRUE,  TRUE,  TRUE),
    (1, 9,  'Luces',              'Activacion de faros LED',                    'AUXILIAR',       FALSE, TRUE,  TRUE),
    (1, 10, 'Sonido',             'Activacion de senal acustica',               'AUXILIAR',       FALSE, TRUE,  TRUE),
    (1, 11, 'Rutina fabrica',     'Disparo de rutina demostrativa de fabrica',  'AUXILIAR',       FALSE, FALSE, TRUE),
    (1, 12, 'Detener',            'Paro general de emergencia prioritario',     'EMERGENCIA',     FALSE, TRUE,  TRUE),
    (1, 13, 'Encender',           'Encendido principal de electronica',         'AUXILIAR',       FALSE, FALSE, TRUE),
    (1, 14, 'Apagar',             'Apagado principal de electronica',           'AUXILIAR',       FALSE, FALSE, TRUE)
ON DUPLICATE KEY UPDATE
    nombre_base = VALUES(nombre_base),
    categoria = VALUES(categoria),
    admite_pulso = VALUES(admite_pulso),
    habilitado_invitado_base = VALUES(habilitado_invitado_base);

INSERT INTO unidades_iot (id, nombre, modelo_id, modelo_texto, numero_serie, controlador_hw, descripcion, estado_comercial, propietario_id, activo)
VALUES
    (1, 'Orquidea Exhibicion 01', 1, 'Grua Orquidea IoT 14 Funciones', 'ORQ-SN-0001', 'ESP32', 'Unidad demostrativa abierta para pruebas de exhibicion', 'EXHIBICION', NULL, TRUE),
    (2, 'Orquidea Propietario 02', 1, 'Grua Orquidea IoT 14 Funciones', 'ORQ-SN-0002', 'ESP32', 'Unidad asignada a propietario con soporte temporal bajo demanda', 'VENDIDO', 2, TRUE)
ON DUPLICATE KEY UPDATE
    nombre = VALUES(nombre),
    estado_comercial = VALUES(estado_comercial),
    propietario_id = VALUES(propietario_id);

INSERT INTO comandos_unidad (vehiculo_id, codigo_logico, codigo_fisico, nombre, descripcion, categoria, protegido, duracion_ms, permitido_invitado, activo)
SELECT u.id, c.codigo_fisico, c.codigo_fisico, c.nombre_base, c.descripcion, c.categoria,
       IF(c.codigo_fisico = 12, TRUE, FALSE), NULL, c.habilitado_invitado_base, c.activo
FROM unidades_iot u
JOIN capacidades_modelo c ON c.modelo_id = u.modelo_id
WHERE u.id IN (1, 2)
ON DUPLICATE KEY UPDATE
    nombre = VALUES(nombre),
    categoria = VALUES(categoria),
    protegido = VALUES(protegido);

INSERT INTO telemetria_instantanea (vehiculo_id, ultimo_comando_id, hw_en_linea)
VALUES (1, NULL, FALSE), (2, NULL, FALSE)
ON DUPLICATE KEY UPDATE hw_en_linea = VALUES(hw_en_linea);

INSERT INTO rutinas_autonomas (id, vehiculo_id, modelo_id, nombre, descripcion, ambito, propietario_id, activo)
VALUES
    (1, 1, 1, 'Demostracion Orquidea', 'Recorrido de exhibicion con giro, elevacion y luces', 'FABRICA', NULL, TRUE),
    (2, 2, 1, 'Calibracion Propietario', 'Rutina privada de verificacion de actuadores', 'PRIVADA', 2, TRUE)
ON DUPLICATE KEY UPDATE
    nombre = VALUES(nombre),
    descripcion = VALUES(descripcion);

-- ============================================================================
-- PROCEDIMIENTOS ALMACENADOS (29) — 100 % COMPATIBLES CON AMAZON RDS MYSQL 8
-- Todos declarados con SQL SECURITY INVOKER (0 clausulas DEFINER / 0 SUPER).
-- ============================================================================

DELIMITER $$

-- 1. pa_listar_unidades
DROP PROCEDURE IF EXISTS pa_listar_unidades$$
CREATE PROCEDURE pa_listar_unidades()
SQL SECURITY INVOKER
BEGIN
    SELECT u.id, u.nombre, u.modelo_id, u.modelo_texto, u.numero_serie, u.controlador_hw,
           u.descripcion, u.estado_comercial, u.propietario_id, u.activo, u.dado_baja_en, u.creado_en,
           m.clave_modelo, m.url_ilustracion, p.nombre AS propietario_nombre, p.email AS propietario_email
      FROM unidades_iot u
 LEFT JOIN catalogo_modelos m ON m.id = u.modelo_id
 LEFT JOIN cuentas_usuario p ON p.id = u.propietario_id
     ORDER BY u.id ASC;
END$$

-- 2. pa_obtener_unidad
DROP PROCEDURE IF EXISTS pa_obtener_unidad$$
CREATE PROCEDURE pa_obtener_unidad(IN p_vehiculo_id BIGINT UNSIGNED)
SQL SECURITY INVOKER
BEGIN
    SELECT u.id, u.nombre, u.modelo_id, u.modelo_texto, u.numero_serie, u.controlador_hw,
           u.descripcion, u.estado_comercial, u.propietario_id, u.activo, u.dado_baja_en, u.creado_en,
           m.clave_modelo, m.url_ilustracion, p.nombre AS propietario_nombre, p.email AS propietario_email
      FROM unidades_iot u
 LEFT JOIN catalogo_modelos m ON m.id = u.modelo_id
 LEFT JOIN cuentas_usuario p ON p.id = u.propietario_id
     WHERE u.id = p_vehiculo_id;
END$$

-- 3. pa_crear_unidad
DROP PROCEDURE IF EXISTS pa_crear_unidad$$
CREATE PROCEDURE pa_crear_unidad(
    IN p_nombre VARCHAR(120),
    IN p_modelo_id BIGINT UNSIGNED,
    IN p_modelo_texto VARCHAR(120),
    IN p_numero_serie VARCHAR(64),
    IN p_controlador_hw VARCHAR(60),
    IN p_descripcion VARCHAR(255),
    IN p_estado_comercial VARCHAR(20),
    IN p_propietario_id BIGINT UNSIGNED
)
SQL SECURITY INVOKER
BEGIN
    DECLARE v_nueva_id BIGINT UNSIGNED;

    INSERT INTO unidades_iot (
        nombre, modelo_id, modelo_texto, numero_serie, controlador_hw,
        descripcion, estado_comercial, propietario_id, activo
    ) VALUES (
        p_nombre, p_modelo_id, p_modelo_texto, p_numero_serie, p_controlador_hw,
        p_descripcion, COALESCE(p_estado_comercial, 'DISPONIBLE'), p_propietario_id, TRUE
    );

    SET v_nueva_id = LAST_INSERT_ID();

    INSERT IGNORE INTO telemetria_instantanea (vehiculo_id, ultimo_comando_id, hw_en_linea)
    VALUES (v_nueva_id, NULL, FALSE);

    SELECT v_nueva_id AS id;
END$$

-- 4. pa_actualizar_unidad
DROP PROCEDURE IF EXISTS pa_actualizar_unidad$$
CREATE PROCEDURE pa_actualizar_unidad(
    IN p_vehiculo_id BIGINT UNSIGNED,
    IN p_nombre VARCHAR(120),
    IN p_modelo_id BIGINT UNSIGNED,
    IN p_modelo_texto VARCHAR(120),
    IN p_numero_serie VARCHAR(64),
    IN p_controlador_hw VARCHAR(60),
    IN p_descripcion VARCHAR(255),
    IN p_estado_comercial VARCHAR(20),
    IN p_activo BOOLEAN
)
SQL SECURITY INVOKER
BEGIN
    UPDATE unidades_iot
       SET nombre = p_nombre,
           modelo_id = p_modelo_id,
           modelo_texto = p_modelo_texto,
           numero_serie = p_numero_serie,
           controlador_hw = p_controlador_hw,
           descripcion = p_descripcion,
           estado_comercial = p_estado_comercial,
           activo = p_activo
     WHERE id = p_vehiculo_id;

    SELECT ROW_COUNT() AS filas_actualizadas;
END$$

-- 5. pa_eliminar_unidad_hibrida
DROP PROCEDURE IF EXISTS pa_eliminar_unidad_hibrida$$
CREATE PROCEDURE pa_eliminar_unidad_hibrida(IN p_vehiculo_id BIGINT UNSIGNED)
SQL SECURITY INVOKER
BEGIN
    DECLARE v_existe INT DEFAULT 0;
    DECLARE v_tiene_historial INT DEFAULT 0;
    DECLARE v_tiene_trazabilidad INT DEFAULT 0;
    DECLARE v_tiene_reservas INT DEFAULT 0;
    DECLARE v_tiene_soporte INT DEFAULT 0;

    SELECT COUNT(*) INTO v_existe FROM unidades_iot WHERE id = p_vehiculo_id;

    IF v_existe = 0 THEN
        SELECT 'NO_ENCONTRADO' AS modo_baja, 'La unidad solicitada no existe.' AS mensaje;
    ELSE
        SELECT EXISTS(SELECT 1 FROM historial_comandos WHERE vehiculo_id = p_vehiculo_id LIMIT 1)
          INTO v_tiene_historial;
        SELECT EXISTS(SELECT 1 FROM trazabilidad_propietarios WHERE vehiculo_id = p_vehiculo_id LIMIT 1)
          INTO v_tiene_trazabilidad;
        SELECT EXISTS(SELECT 1 FROM reservas_exhibicion WHERE vehiculo_id = p_vehiculo_id LIMIT 1)
          INTO v_tiene_reservas;
        SELECT EXISTS(SELECT 1 FROM pases_soporte WHERE vehiculo_id = p_vehiculo_id LIMIT 1)
          INTO v_tiene_soporte;

        IF v_tiene_historial = 1 OR v_tiene_trazabilidad = 1 OR v_tiene_reservas = 1 OR v_tiene_soporte = 1 THEN
            UPDATE unidades_iot
               SET activo = FALSE,
                   estado_comercial = 'INACTIVO',
                   dado_baja_en = COALESCE(dado_baja_en, CURRENT_TIMESTAMP)
             WHERE id = p_vehiculo_id;

            SELECT 'BAJA_LOGICA' AS modo_baja,
                   'La unidad conserva historial y se desactivo de forma logica.' AS mensaje;
        ELSE
            DELETE FROM unidades_iot WHERE id = p_vehiculo_id;

            SELECT 'ELIMINACION_FISICA' AS modo_baja,
                   'Unidad sin historial eliminada definitivamente.' AS mensaje;
        END IF;
    END IF;
END$$

-- 6. pa_asignar_propietario_unidad
DROP PROCEDURE IF EXISTS pa_asignar_propietario_unidad$$
CREATE PROCEDURE pa_asignar_propietario_unidad(
    IN p_vehiculo_id BIGINT UNSIGNED,
    IN p_nuevo_propietario_id BIGINT UNSIGNED,
    IN p_nuevo_estado_comercial VARCHAR(20),
    IN p_asignado_por_id BIGINT UNSIGNED,
    IN p_motivo VARCHAR(255)
)
SQL SECURITY INVOKER
BEGIN
    DECLARE v_unidad_id BIGINT UNSIGNED DEFAULT NULL;
    DECLARE v_propietario_anterior BIGINT UNSIGNED DEFAULT NULL;
    DECLARE v_estado_final VARCHAR(20);

    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_unidad_id = NULL;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    SELECT id, propietario_id
      INTO v_unidad_id, v_propietario_anterior
      FROM unidades_iot
     WHERE id = p_vehiculo_id
       FOR UPDATE;

    IF v_unidad_id IS NULL THEN
        ROLLBACK;
        SELECT 0 AS encontrada, NULL AS propietario_anterior_id;
    ELSE
        SET v_estado_final = COALESCE(
            NULLIF(TRIM(p_nuevo_estado_comercial), ''),
            IF(p_nuevo_propietario_id IS NOT NULL, 'VENDIDO', 'DISPONIBLE')
        );

        UPDATE unidades_iot
           SET propietario_id = p_nuevo_propietario_id,
               estado_comercial = v_estado_final
         WHERE id = p_vehiculo_id;

        INSERT INTO trazabilidad_propietarios (
            vehiculo_id, propietario_anterior_id, propietario_nuevo_id, asignado_por_id, motivo
        ) VALUES (
            p_vehiculo_id, v_propietario_anterior, p_nuevo_propietario_id, p_asignado_por_id, COALESCE(p_motivo, '')
        );

        UPDATE pases_soporte
           SET estado = 'REVOCADO',
               revocado_en = CURRENT_TIMESTAMP,
               revocado_por_id = p_asignado_por_id
         WHERE vehiculo_id = p_vehiculo_id
           AND estado = 'ACTIVO';

        INSERT INTO bitacora_auditoria (
            usuario_id, rol_actor, accion, recurso_tipo, recurso_id, resultado, detalle_json
        ) VALUES (
            p_asignado_por_id, 'ADMIN', 'ASIGNAR_PROPIETARIO', 'VEHICULO',
            CAST(p_vehiculo_id AS CHAR), 'EXITO',
            JSON_OBJECT(
                'propietario_anterior_id', v_propietario_anterior,
                'propietario_nuevo_id', p_nuevo_propietario_id,
                'motivo', COALESCE(p_motivo, '')
            )
        );

        COMMIT;
        SELECT 1 AS encontrada, v_propietario_anterior AS propietario_anterior_id;
    END IF;
END$$

-- 7. pa_obtener_telemetria_unidad
DROP PROCEDURE IF EXISTS pa_obtener_telemetria_unidad$$
CREATE PROCEDURE pa_obtener_telemetria_unidad(IN p_vehiculo_id BIGINT UNSIGNED)
SQL SECURITY INVOKER
BEGIN
    SELECT t.vehiculo_id, u.nombre AS vehiculo_nombre,
           t.ultimo_comando_id, t.hw_en_linea, t.actualizado_en,
           c.nombre AS comando_nombre, c.codigo_logico, c.codigo_fisico, c.duracion_ms
      FROM telemetria_instantanea t
      JOIN unidades_iot u ON u.id = t.vehiculo_id
 LEFT JOIN comandos_unidad c ON c.id = t.ultimo_comando_id
     WHERE t.vehiculo_id = p_vehiculo_id;
END$$

-- 8. pa_actualizar_telemetria_unidad
DROP PROCEDURE IF EXISTS pa_actualizar_telemetria_unidad$$
CREATE PROCEDURE pa_actualizar_telemetria_unidad(
    IN p_vehiculo_id BIGINT UNSIGNED,
    IN p_ultimo_comando_id BIGINT UNSIGNED,
    IN p_hw_en_linea BOOLEAN
)
SQL SECURITY INVOKER
BEGIN
    INSERT INTO telemetria_instantanea (vehiculo_id, ultimo_comando_id, hw_en_linea)
    VALUES (p_vehiculo_id, p_ultimo_comando_id, COALESCE(p_hw_en_linea, FALSE))
    ON DUPLICATE KEY UPDATE
        ultimo_comando_id = VALUES(ultimo_comando_id),
        hw_en_linea = VALUES(hw_en_linea),
        actualizado_en = CURRENT_TIMESTAMP;

    SELECT ROW_COUNT() AS filas_actualizadas;
END$$

-- 9. pa_listar_comandos_unidad
DROP PROCEDURE IF EXISTS pa_listar_comandos_unidad$$
CREATE PROCEDURE pa_listar_comandos_unidad(IN p_vehiculo_id BIGINT UNSIGNED)
SQL SECURITY INVOKER
BEGIN
    SELECT id, vehiculo_id, codigo_logico, codigo_fisico, nombre, descripcion,
           categoria, protegido, duracion_ms, permitido_invitado, activo
      FROM comandos_unidad
     WHERE vehiculo_id = p_vehiculo_id
     ORDER BY codigo_logico ASC;
END$$

-- 10. pa_crear_comando_base
DROP PROCEDURE IF EXISTS pa_crear_comando_base$$
CREATE PROCEDURE pa_crear_comando_base(
    IN p_vehiculo_id BIGINT UNSIGNED,
    IN p_nombre VARCHAR(80),
    IN p_codigo_logico INT,
    IN p_descripcion VARCHAR(255),
    IN p_categoria VARCHAR(20),
    IN p_protegido BOOLEAN
)
SQL SECURITY INVOKER
BEGIN
    INSERT INTO comandos_unidad (
        vehiculo_id, codigo_logico, codigo_fisico, nombre, descripcion,
        categoria, protegido, duracion_ms, permitido_invitado, activo
    ) VALUES (
        p_vehiculo_id, p_codigo_logico, p_codigo_logico, p_nombre, COALESCE(p_descripcion, ''),
        COALESCE(p_categoria, 'DESPLAZAMIENTO'), COALESCE(p_protegido, FALSE), NULL, FALSE, TRUE
    );

    SELECT LAST_INSERT_ID() AS id;
END$$

-- 11. pa_crear_comando_validado
DROP PROCEDURE IF EXISTS pa_crear_comando_validado$$
CREATE PROCEDURE pa_crear_comando_validado(
    IN p_vehiculo_id BIGINT UNSIGNED,
    IN p_codigo_logico INT,
    IN p_codigo_fisico INT,
    IN p_nombre VARCHAR(80),
    IN p_descripcion VARCHAR(255),
    IN p_categoria VARCHAR(20),
    IN p_protegido BOOLEAN,
    IN p_duracion_ms INT UNSIGNED,
    IN p_permitido_invitado BOOLEAN,
    IN p_activo BOOLEAN
)
SQL SECURITY INVOKER
BEGIN
    DECLARE v_modelo_id BIGINT UNSIGNED DEFAULT NULL;
    DECLARE v_admite_pulso TINYINT(1) DEFAULT 1;
    DECLARE v_existe_cap INT DEFAULT 0;

    SELECT modelo_id INTO v_modelo_id
      FROM unidades_iot
     WHERE id = p_vehiculo_id;

    IF v_modelo_id IS NOT NULL THEN
        SELECT COUNT(*), COALESCE(MAX(admite_pulso), 0)
          INTO v_existe_cap, v_admite_pulso
          FROM capacidades_modelo
         WHERE modelo_id = v_modelo_id
           AND codigo_fisico = p_codigo_fisico
           AND activo = TRUE;

        IF v_existe_cap = 0 THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'codigo_fisico incompatible con las capacidades activas del modelo de la unidad.';
        END IF;

        IF p_duracion_ms IS NOT NULL AND p_duracion_ms > 0 AND v_admite_pulso = 0 THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Esta capacidad fisica no admite ejecucion temporizada (duracion_ms).';
        END IF;
    END IF;

    INSERT INTO comandos_unidad (
        vehiculo_id, codigo_logico, codigo_fisico, nombre, descripcion,
        categoria, protegido, duracion_ms, permitido_invitado, activo
    ) VALUES (
        p_vehiculo_id, p_codigo_logico, p_codigo_fisico, p_nombre, COALESCE(p_descripcion, ''),
        COALESCE(p_categoria, 'DESPLAZAMIENTO'), COALESCE(p_protegido, FALSE),
        IF(p_duracion_ms = 0, NULL, p_duracion_ms),
        COALESCE(p_permitido_invitado, FALSE),
        COALESCE(p_activo, TRUE)
    );

    SELECT LAST_INSERT_ID() AS id;
END$$

-- 12. pa_actualizar_comando_base
DROP PROCEDURE IF EXISTS pa_actualizar_comando_base$$
CREATE PROCEDURE pa_actualizar_comando_base(
    IN p_comando_id BIGINT UNSIGNED,
    IN p_nombre VARCHAR(80),
    IN p_codigo_logico INT,
    IN p_descripcion VARCHAR(255),
    IN p_activo BOOLEAN
)
SQL SECURITY INVOKER
BEGIN
    UPDATE comandos_unidad
       SET nombre = p_nombre,
           codigo_logico = p_codigo_logico,
           descripcion = COALESCE(p_descripcion, ''),
           activo = p_activo
     WHERE id = p_comando_id;

    SELECT ROW_COUNT() AS filas_actualizadas;
END$$

-- 13. pa_actualizar_comando_validado
DROP PROCEDURE IF EXISTS pa_actualizar_comando_validado$$
CREATE PROCEDURE pa_actualizar_comando_validado(
    IN p_comando_id BIGINT UNSIGNED,
    IN p_nombre VARCHAR(80),
    IN p_codigo_fisico INT,
    IN p_descripcion VARCHAR(255),
    IN p_duracion_ms INT UNSIGNED,
    IN p_permitido_invitado BOOLEAN,
    IN p_activo BOOLEAN
)
SQL SECURITY INVOKER
BEGIN
    DECLARE v_modelo_id BIGINT UNSIGNED DEFAULT NULL;
    DECLARE v_admite_pulso TINYINT(1) DEFAULT 1;
    DECLARE v_existe_cap INT DEFAULT 0;

    SELECT u.modelo_id INTO v_modelo_id
      FROM comandos_unidad c
      JOIN unidades_iot u ON u.id = c.vehiculo_id
     WHERE c.id = p_comando_id;

    IF v_modelo_id IS NOT NULL THEN
        SELECT COUNT(*), COALESCE(MAX(admite_pulso), 0)
          INTO v_existe_cap, v_admite_pulso
          FROM capacidades_modelo
         WHERE modelo_id = v_modelo_id
           AND codigo_fisico = p_codigo_fisico
           AND activo = TRUE;

        IF v_existe_cap = 0 THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'codigo_fisico incompatible con las capacidades activas del modelo de la unidad.';
        END IF;

        IF p_duracion_ms IS NOT NULL AND p_duracion_ms > 0 AND v_admite_pulso = 0 THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Esta capacidad fisica no admite ejecucion temporizada (duracion_ms).';
        END IF;
    END IF;

    UPDATE comandos_unidad
       SET nombre = p_nombre,
           codigo_fisico = p_codigo_fisico,
           descripcion = COALESCE(p_descripcion, ''),
           duracion_ms = IF(p_duracion_ms = 0, NULL, p_duracion_ms),
           permitido_invitado = COALESCE(p_permitido_invitado, FALSE),
           activo = COALESCE(p_activo, TRUE)
     WHERE id = p_comando_id;

    SELECT ROW_COUNT() AS filas_actualizadas;
END$$

-- 14. pa_eliminar_comando_unidad
DROP PROCEDURE IF EXISTS pa_eliminar_comando_unidad$$
CREATE PROCEDURE pa_eliminar_comando_unidad(IN p_comando_id BIGINT UNSIGNED)
SQL SECURITY INVOKER
BEGIN
    DELETE FROM comandos_unidad WHERE id = p_comando_id;
    SELECT ROW_COUNT() AS filas_eliminadas;
END$$

-- 15. pa_registrar_historial_comando
DROP PROCEDURE IF EXISTS pa_registrar_historial_comando$$
CREATE PROCEDURE pa_registrar_historial_comando(
    IN p_vehiculo_id BIGINT UNSIGNED,
    IN p_comando_id BIGINT UNSIGNED,
    IN p_usuario_id BIGINT UNSIGNED,
    IN p_codigo_fisico INT,
    IN p_origen VARCHAR(40),
    IN p_estado VARCHAR(40),
    IN p_duracion_ms INT UNSIGNED
)
SQL SECURITY INVOKER
BEGIN
    INSERT INTO historial_comandos (
        vehiculo_id, comando_id, usuario_id, codigo_fisico, origen, estado, duracion_ms
    ) VALUES (
        p_vehiculo_id, p_comando_id, p_usuario_id, p_codigo_fisico,
        COALESCE(p_origen, 'WEB'), COALESCE(p_estado, 'ACEPTADO'), p_duracion_ms
    );

    SELECT LAST_INSERT_ID() AS id;
END$$

-- 16. pa_listar_historial_unidad
DROP PROCEDURE IF EXISTS pa_listar_historial_unidad$$
CREATE PROCEDURE pa_listar_historial_unidad(
    IN p_vehiculo_id BIGINT UNSIGNED,
    IN p_limite INT,
    IN p_origen VARCHAR(40)
)
SQL SECURITY INVOKER
BEGIN
    DECLARE v_limite INT DEFAULT 25;
    SET v_limite = GREATEST(1, LEAST(100, COALESCE(p_limite, 25)));

    SELECT h.id, h.vehiculo_id, h.comando_id, h.usuario_id, h.codigo_fisico,
           h.origen, h.estado, h.duracion_ms, h.creado_en,
           c.nombre AS nombre_comando, c.codigo_logico
      FROM historial_comandos h
 LEFT JOIN comandos_unidad c ON c.id = h.comando_id
     WHERE h.vehiculo_id = p_vehiculo_id
       AND (p_origen IS NULL OR TRIM(p_origen) = '' OR UPPER(h.origen) = UPPER(TRIM(p_origen)))
     ORDER BY h.creado_en DESC, h.id DESC
     LIMIT v_limite;
END$$

-- 17. pa_listar_rutinas_unidad
DROP PROCEDURE IF EXISTS pa_listar_rutinas_unidad$$
CREATE PROCEDURE pa_listar_rutinas_unidad(IN p_vehiculo_id BIGINT UNSIGNED)
SQL SECURITY INVOKER
BEGIN
    SELECT id, vehiculo_id, modelo_id, nombre, descripcion, ambito, propietario_id, activo, creado_en
      FROM rutinas_autonomas
     WHERE vehiculo_id = p_vehiculo_id
     ORDER BY id ASC;
END$$

-- 18. pa_crear_rutina
DROP PROCEDURE IF EXISTS pa_crear_rutina$$
CREATE PROCEDURE pa_crear_rutina(
    IN p_vehiculo_id BIGINT UNSIGNED,
    IN p_modelo_id BIGINT UNSIGNED,
    IN p_nombre VARCHAR(100),
    IN p_descripcion VARCHAR(255),
    IN p_ambito VARCHAR(20),
    IN p_propietario_id BIGINT UNSIGNED
)
SQL SECURITY INVOKER
BEGIN
    DECLARE v_ambito VARCHAR(20);
    SET v_ambito = UPPER(COALESCE(p_ambito, 'FABRICA'));

    INSERT INTO rutinas_autonomas (
        vehiculo_id, modelo_id, nombre, descripcion, ambito, propietario_id, activo
    ) VALUES (
        p_vehiculo_id, p_modelo_id, p_nombre, COALESCE(p_descripcion, ''),
        v_ambito, IF(v_ambito = 'PRIVADA', p_propietario_id, NULL), TRUE
    );

    SELECT LAST_INSERT_ID() AS id;
END$$

-- 19. pa_actualizar_rutina
DROP PROCEDURE IF EXISTS pa_actualizar_rutina$$
CREATE PROCEDURE pa_actualizar_rutina(
    IN p_rutina_id BIGINT UNSIGNED,
    IN p_nombre VARCHAR(100),
    IN p_descripcion VARCHAR(255),
    IN p_activo BOOLEAN
)
SQL SECURITY INVOKER
BEGIN
    UPDATE rutinas_autonomas
       SET nombre = p_nombre,
           descripcion = COALESCE(p_descripcion, ''),
           activo = p_activo
     WHERE id = p_rutina_id;

    SELECT ROW_COUNT() AS filas_actualizadas;
END$$

-- 20. pa_eliminar_rutina
DROP PROCEDURE IF EXISTS pa_eliminar_rutina$$
CREATE PROCEDURE pa_eliminar_rutina(IN p_rutina_id BIGINT UNSIGNED)
SQL SECURITY INVOKER
BEGIN
    DELETE FROM rutinas_autonomas WHERE id = p_rutina_id;
    SELECT ROW_COUNT() AS filas_eliminadas;
END$$

-- 21. pa_listar_pasos_rutina
DROP PROCEDURE IF EXISTS pa_listar_pasos_rutina$$
CREATE PROCEDURE pa_listar_pasos_rutina(IN p_rutina_id BIGINT UNSIGNED)
SQL SECURITY INVOKER
BEGIN
    SELECT p.id, p.rutina_id, p.orden, p.comando_id, p.duracion_ms, p.pausa_ms,
           c.nombre AS nombre_comando, c.codigo_fisico, c.codigo_logico
      FROM pasos_rutina p
      JOIN comandos_unidad c ON c.id = p.comando_id
     WHERE p.rutina_id = p_rutina_id
     ORDER BY p.orden ASC;
END$$

-- 22. pa_agregar_paso_rutina
DROP PROCEDURE IF EXISTS pa_agregar_paso_rutina$$
CREATE PROCEDURE pa_agregar_paso_rutina(
    IN p_rutina_id BIGINT UNSIGNED,
    IN p_comando_id BIGINT UNSIGNED,
    IN p_orden INT,
    IN p_duracion_ms INT UNSIGNED,
    IN p_pausa_ms INT UNSIGNED
)
SQL SECURITY INVOKER
BEGIN
    INSERT INTO pasos_rutina (rutina_id, comando_id, orden, duracion_ms, pausa_ms)
    VALUES (p_rutina_id, p_comando_id, p_orden, p_duracion_ms, COALESCE(p_pausa_ms, 0));

    SELECT LAST_INSERT_ID() AS id;
END$$

-- 23. pa_actualizar_paso_rutina
DROP PROCEDURE IF EXISTS pa_actualizar_paso_rutina$$
CREATE PROCEDURE pa_actualizar_paso_rutina(
    IN p_paso_id BIGINT UNSIGNED,
    IN p_comando_id BIGINT UNSIGNED,
    IN p_orden INT,
    IN p_duracion_ms INT UNSIGNED,
    IN p_pausa_ms INT UNSIGNED
)
SQL SECURITY INVOKER
BEGIN
    UPDATE pasos_rutina
       SET comando_id = p_comando_id,
           orden = p_orden,
           duracion_ms = p_duracion_ms,
           pausa_ms = COALESCE(p_pausa_ms, 0)
     WHERE id = p_paso_id;

    SELECT ROW_COUNT() AS filas_actualizadas;
END$$

-- 24. pa_eliminar_paso_rutina
DROP PROCEDURE IF EXISTS pa_eliminar_paso_rutina$$
CREATE PROCEDURE pa_eliminar_paso_rutina(IN p_paso_id BIGINT UNSIGNED)
SQL SECURITY INVOKER
BEGIN
    DELETE FROM pasos_rutina WHERE id = p_paso_id;
    SELECT ROW_COUNT() AS filas_eliminadas;
END$$

-- 25. pa_iniciar_reserva_invitado
DROP PROCEDURE IF EXISTS pa_iniciar_reserva_invitado$$
CREATE PROCEDURE pa_iniciar_reserva_invitado(
    IN p_vehiculo_id BIGINT UNSIGNED,
    IN p_usuario_invitado_id BIGINT UNSIGNED,
    IN p_identificador_visitante VARCHAR(80),
    IN p_duracion_seg INT UNSIGNED
)
SQL SECURITY INVOKER
BEGIN
    DECLARE v_estado_comercial VARCHAR(20) DEFAULT NULL;
    DECLARE v_activo TINYINT(1) DEFAULT 0;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    SELECT estado_comercial, activo
      INTO v_estado_comercial, v_activo
      FROM unidades_iot
     WHERE id = p_vehiculo_id
       FOR UPDATE;

    IF v_activo <> 1 OR v_estado_comercial <> 'EXHIBICION' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'La unidad no se encuentra activa en modo EXHIBICION.';
    END IF;

    UPDATE reservas_exhibicion
       SET estado = 'EXPIRADA',
           cerrada_en = expira_en
     WHERE vehiculo_id = p_vehiculo_id
       AND estado = 'ACTIVA'
       AND expira_en <= CURRENT_TIMESTAMP;

    INSERT INTO reservas_exhibicion (
        vehiculo_id, usuario_invitado_id, identificador_visitante, estado,
        duracion_seg, inicia_en, expira_en
    ) VALUES (
        p_vehiculo_id, p_usuario_invitado_id, p_identificador_visitante, 'ACTIVA',
        p_duracion_seg, CURRENT_TIMESTAMP, TIMESTAMPADD(SECOND, p_duracion_seg, CURRENT_TIMESTAMP)
    );

    SELECT LAST_INSERT_ID() AS id;
    COMMIT;
END$$

-- 26. pa_cerrar_reserva_invitado
DROP PROCEDURE IF EXISTS pa_cerrar_reserva_invitado$$
CREATE PROCEDURE pa_cerrar_reserva_invitado(
    IN p_reserva_id BIGINT UNSIGNED,
    IN p_estado_final VARCHAR(20)
)
SQL SECURITY INVOKER
BEGIN
    DECLARE v_estado VARCHAR(20);
    SET v_estado = UPPER(TRIM(COALESCE(p_estado_final, '')));

    IF v_estado NOT IN ('FINALIZADA', 'CANCELADA', 'EXPIRADA') THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Estado de cierre invalido. Use FINALIZADA, CANCELADA o EXPIRADA.';
    END IF;

    UPDATE reservas_exhibicion
       SET estado = v_estado,
           cerrada_en = CURRENT_TIMESTAMP
     WHERE id = p_reserva_id
       AND estado = 'ACTIVA';

    SELECT ROW_COUNT() AS filas_actualizadas;
END$$

-- 27. pa_otorgar_pase_soporte
DROP PROCEDURE IF EXISTS pa_otorgar_pase_soporte$$
CREATE PROCEDURE pa_otorgar_pase_soporte(
    IN p_vehiculo_id BIGINT UNSIGNED,
    IN p_propietario_id BIGINT UNSIGNED,
    IN p_admin_autorizado_id BIGINT UNSIGNED,
    IN p_motivo VARCHAR(255),
    IN p_duracion_min INT UNSIGNED
)
SQL SECURITY INVOKER
BEGIN
    DECLARE v_dueno_real BIGINT UNSIGNED DEFAULT NULL;

    SELECT propietario_id INTO v_dueno_real
      FROM unidades_iot
     WHERE id = p_vehiculo_id
       AND estado_comercial = 'VENDIDO';

    IF v_dueno_real IS NULL OR v_dueno_real <> p_propietario_id THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Solo el propietario actual de una unidad VENDIDO puede autorizar soporte.';
    END IF;

    INSERT INTO pases_soporte (
        vehiculo_id, propietario_id, admin_autorizado_id, motivo,
        estado, duracion_min, inicia_en, expira_en
    ) VALUES (
        p_vehiculo_id, p_propietario_id, p_admin_autorizado_id, p_motivo,
        'ACTIVO', p_duracion_min, CURRENT_TIMESTAMP,
        TIMESTAMPADD(MINUTE, p_duracion_min, CURRENT_TIMESTAMP)
    );

    SELECT LAST_INSERT_ID() AS id;
END$$

-- 28. pa_revocar_pase_soporte
DROP PROCEDURE IF EXISTS pa_revocar_pase_soporte$$
CREATE PROCEDURE pa_revocar_pase_soporte(
    IN p_pase_id BIGINT UNSIGNED,
    IN p_revocado_por_id BIGINT UNSIGNED
)
SQL SECURITY INVOKER
BEGIN
    UPDATE pases_soporte
       SET estado = 'REVOCADO',
           revocado_en = CURRENT_TIMESTAMP,
           revocado_por_id = p_revocado_por_id
     WHERE id = p_pase_id
       AND estado = 'ACTIVO';

    SELECT ROW_COUNT() AS filas_actualizadas;
END$$

-- 29. pa_registrar_bitacora
DROP PROCEDURE IF EXISTS pa_registrar_bitacora$$
CREATE PROCEDURE pa_registrar_bitacora(
    IN p_usuario_id BIGINT UNSIGNED,
    IN p_rol_actor VARCHAR(20),
    IN p_accion VARCHAR(80),
    IN p_recurso_tipo VARCHAR(50),
    IN p_recurso_id VARCHAR(64),
    IN p_resultado VARCHAR(20),
    IN p_detalle_json JSON
)
SQL SECURITY INVOKER
BEGIN
    INSERT INTO bitacora_auditoria (
        usuario_id, rol_actor, accion, recurso_tipo, recurso_id, resultado, detalle_json
    ) VALUES (
        p_usuario_id, p_rol_actor, p_accion, p_recurso_tipo, p_recurso_id, p_resultado, p_detalle_json
    );

    SELECT LAST_INSERT_ID() AS id;
END$$

DELIMITER ;
