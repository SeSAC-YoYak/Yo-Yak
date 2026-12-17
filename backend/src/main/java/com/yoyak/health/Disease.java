package com.yoyak.health;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

@Entity
@Table(name="disease")
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class Disease {

    @Id
    @Column(name = "code", length = 30)
    private String code;

    @Column(name = "name", nullable = false, length = 50)
    private String name;

    @Column(name = "is_common", nullable = false)
    private boolean isCommon;

    @JdbcTypeCode(SqlTypes.SMALLINT)
    @Column(name = "display_order", nullable = false)
    private Integer displayOrder;

}
