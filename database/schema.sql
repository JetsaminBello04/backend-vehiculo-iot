-- ============================================================================
-- Plataforma IoT de Control Vehicular - Esquema Amazon RDS MySQL 8 (14 Tablas)
-- Desarrollado por Jetsamin Bello Gonzales · Plataforma de Control IoT · 2026
-- ============================================================================
-- Compatible al 100 % con Amazon RDS MySQL 8:
--   * Motor InnoDB y utf8mb4_unicode_ci en todas las tablas.
--   * Sin clausulas DEFINER ni privilegios SUPER.
--   * Sin sentencias destructivas DROP DATABASE en el script principal.
--   * Toda logica transaccional (FOR UPDATE) reside en los repositorios Python.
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
        ON UPDATE CASCADE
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
        ON UPDATE CASCADE,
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
