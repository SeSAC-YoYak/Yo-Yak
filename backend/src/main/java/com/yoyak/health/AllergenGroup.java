package com.yoyak.health;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;

// 식품 알레르기 분류 22개 (예: OYSTER 굴). 시드로 채우고 코드에서는 읽기만 한다
@Entity
@Table(name = "allergen_group")
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class AllergenGroup {

    @Id
    @Column(name = "code", length = 30)
    private String code;

    @Column(name = "name", nullable = false, length = 50)
    private String name;
}
